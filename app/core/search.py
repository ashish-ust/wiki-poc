"""Hybrid search (F9) and Ask AI (F10).

Both are filtered to the spaces the caller can read *before* retrieval, so Ask AI can never
quote a page the caller cannot open (principle 5).
"""

from __future__ import annotations

import html
import re
from collections.abc import Sequence
from datetime import UTC
from typing import Literal

from app.core.acl import Acl
from app.core.base import Deps, ServiceBase
from app.core.chunker import approx_tokens
from app.core.errors import NotFoundError, QuotaExceededError, UpstreamError, ValidationError
from app.core.models import Chunk, Message, Principal, Scope, ScoredChunk, Space
from app.core.prompts import NOT_IN_DOCS, PROMPT_VERSION, SYSTEM_PROMPT, user_message
from app.core.views import AskResult, Citation, SearchResult

SearchMode = Literal["hybrid", "keyword", "semantic"]
HL_OPEN, HL_CLOSE = "«", "»"
_CITE_RE = re.compile(r"\[(\d{1,2})\]")
MAX_QUESTION = 2000
MAX_HISTORY = 6


def rrf(lists: Sequence[Sequence[ScoredChunk]], k: int) -> list[ScoredChunk]:
    """Reciprocal rank fusion: score = Σ 1 / (k + rank)."""
    scores: dict[str, float] = {}
    best: dict[str, ScoredChunk] = {}
    for ranked in lists:
        for rank, hit in enumerate(ranked, start=1):
            scores[hit.chunk.id] = scores.get(hit.chunk.id, 0.0) + 1.0 / (k + rank)
            if hit.chunk.id not in best or (hit.snippet and not best[hit.chunk.id].snippet):
                best[hit.chunk.id] = hit
    ordered = sorted(scores, key=lambda cid: scores[cid], reverse=True)
    return [best[cid].model_copy(update={"score": scores[cid]}) for cid in ordered]


def highlight(text: str, query: str, width: int = 240) -> str:
    """A snippet around the first query term, with terms wrapped in «»."""
    terms = [t for t in re.findall(r"\w+", query.lower()) if len(t) > 1]
    lower = text.lower()
    start = min((lower.find(t) for t in terms if t in lower), default=0)
    start = max(0, start - width // 4)
    snippet = text[start : start + width].strip()
    for term in sorted(set(terms), key=len, reverse=True):
        snippet = re.sub(rf"(?i)\b({re.escape(term)})", rf"{HL_OPEN}\1{HL_CLOSE}", snippet)
    prefix = "…" if start > 0 else ""
    suffix = "…" if start + width < len(text) else ""
    return prefix + snippet + suffix


class SearchService(ServiceBase):
    def _scope(self, principal: Principal, space_key: str | None) -> list[str]:
        Acl.require_scope(principal, Scope.READ)
        readable = self._readable_space_ids(principal)
        if space_key:
            space = self._space_by_key(space_key)
            if space.id not in readable:
                raise NotFoundError("space not found")
            return [space.id]
        return readable

    def retrieve(
        self, query: str, space_ids: list[str], mode: SearchMode, k: int, label: str | None = None
    ) -> list[ScoredChunk]:
        if not space_ids or not query.strip():
            return []
        fetch = self.settings.retrieval_k
        keyword: list[ScoredChunk] = []
        semantic: list[ScoredChunk] = []
        if mode in ("keyword", "hybrid"):
            keyword = self.deps.index.keyword(query, space_ids, fetch, label)
        if mode in ("semantic", "hybrid"):
            vector = self.deps.embedder.embed([query])[0]
            semantic = self.deps.index.semantic(vector, space_ids, fetch, label)
        if mode == "keyword":
            return keyword[:k]
        if mode == "semantic":
            return semantic[:k]
        return rrf([keyword, semantic], self.settings.rrf_k)[:k]

    def search(
        self,
        principal: Principal,
        query: str,
        *,
        mode: SearchMode = "hybrid",
        space_key: str | None = None,
        label: str | None = None,
        limit: int = 10,
    ) -> list[SearchResult]:
        space_ids = self._scope(principal, space_key)
        hits = self.retrieve(query, space_ids, mode, max(1, min(limit, 50)) * 2, label)
        spaces = {s.id: s for s in self.store.list_spaces()}
        results: list[SearchResult] = []
        seen: set[tuple[str, str]] = set()
        for hit in hits:
            c = hit.chunk
            if (c.page_id, c.anchor) in seen or c.space_id not in spaces:
                continue
            seen.add((c.page_id, c.anchor))
            snippet = hit.snippet or highlight(c.text, query)
            results.append(
                SearchResult(
                    page_id=c.page_id,
                    space_id=c.space_id,
                    space_key=spaces[c.space_id].key,
                    title=c.title,
                    path=c.path,
                    anchor=c.anchor,
                    snippet=snippet,
                    score=hit.score,
                )
            )
            if len(results) >= limit:
                break
        return results


class AskService(ServiceBase):
    def __init__(self, deps: Deps, search: SearchService) -> None:
        super().__init__(deps)
        self.search = search

    def ask(
        self,
        principal: Principal,
        question: str,
        *,
        space_keys: list[str] | None = None,
        model: str | None = None,
        history: Sequence[Message] = (),
    ) -> AskResult:
        question = question.strip()
        if not question:
            raise ValidationError("question is required")
        if len(question) > MAX_QUESTION:
            raise ValidationError(f"question is longer than {MAX_QUESTION} characters")
        space_ids = self._space_ids(principal, space_keys)
        spaces = {s.id: s for s in self.store.list_spaces()}
        chosen = self._model(model, spaces, space_ids)  # validate before spending quota
        self._check_quota(principal)
        history = list(history)[-MAX_HISTORY:]
        query = " ".join([*[m.content for m in history if m.role == "user"][-1:], question])
        hits = self.search.retrieve(query, space_ids, "hybrid", self.settings.answer_k)
        chunks = self._budget([h.chunk for h in hits])
        if not chunks:
            return AskResult(
                answer=NOT_IN_DOCS,
                citations=[],
                model=chosen,
                input_tokens=0,
                output_tokens=0,
                covered=False,
                prompt_version=PROMPT_VERSION,
            )
        messages = [*history, Message(role="user", content=user_message(question, chunks))]
        try:
            completion = self.deps.llm.complete(
                SYSTEM_PROMPT, messages, model=chosen, max_tokens=self.settings.max_output_tokens
            )
        except UpstreamError:
            raise
        except Exception as exc:
            raise UpstreamError(f"the language model failed: {type(exc).__name__}") from exc
        citations = self._citations(completion.text, chunks, spaces)
        return AskResult(
            answer=completion.text,
            citations=citations,
            model=completion.model,
            input_tokens=completion.usage.input_tokens,
            output_tokens=completion.usage.output_tokens,
            covered=not completion.text.strip().startswith(NOT_IN_DOCS),
            prompt_version=PROMPT_VERSION,
        )

    def _space_ids(self, principal: Principal, space_keys: list[str] | None) -> list[str]:
        readable = self.search._scope(principal, None)
        if not space_keys:
            return readable
        wanted = []
        for key in space_keys:
            space = self._space_by_key(key)
            if space.id not in readable:
                raise NotFoundError("space not found")
            wanted.append(space.id)
        return wanted

    def _check_quota(self, principal: Principal) -> None:
        quota = self.settings.daily_question_quota
        if quota <= 0:
            return
        day = self.clock.now().astimezone(UTC).strftime("%Y-%m-%d")
        used = self.store.incr_counter(f"ask:{principal.user_id}:{day}", ttl_seconds=2 * 86400)
        if used > quota:
            raise QuotaExceededError(f"daily question quota of {quota} reached")

    def _budget(self, chunks: list[Chunk]) -> list[Chunk]:
        result: list[Chunk] = []
        used = 0
        for chunk in chunks:
            cost = approx_tokens(chunk.text) + 20
            if used + cost > self.settings.max_context_tokens and result:
                break
            result.append(chunk)
            used += cost
        return result

    def _model(self, requested: str | None, spaces: dict[str, Space], space_ids: list[str]) -> str:
        if requested:
            if requested not in self.settings.allowed_models:
                allowed = ", ".join(self.settings.allowed_models)
                raise ValidationError(f"unknown model {requested!r}; allowed: {allowed}")
            return requested
        if len(space_ids) == 1 and space_ids[0] in spaces and spaces[space_ids[0]].default_model:
            return spaces[space_ids[0]].default_model or self.settings.default_model
        return self.settings.default_model

    @staticmethod
    def _citations(answer: str, chunks: list[Chunk], spaces: dict[str, Space]) -> list[Citation]:
        cited = sorted({int(n) for n in _CITE_RE.findall(answer) if 1 <= int(n) <= len(chunks)})
        result: list[Citation] = []
        for n in cited:
            c = chunks[n - 1]
            key = spaces[c.space_id].key if c.space_id in spaces else ""
            anchor = f"#{c.anchor}" if c.anchor else ""
            result.append(
                Citation(
                    n=n,
                    page_id=c.page_id,
                    space_key=key,
                    title=html.unescape(c.title),
                    path=c.path,
                    anchor=c.anchor,
                    url=f"/pages/{c.page_id}{anchor}",
                )
            )
        return result
