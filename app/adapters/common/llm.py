"""LLM adapters and a router that maps model aliases to providers.

Model aliases are configured as ``{"alias": "provider:model-id"}``; for example
``{"nova-lite": "bedrock:apac.amazon.nova-lite-v1:0", "local": "ollama:llama3.2"}``.
Providers: ``bedrock``, ``anthropic``, ``ollama``, ``extractive`` (no model; quotes passages).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any, cast

import httpx

from app.core.errors import UpstreamError, ValidationError
from app.core.models import Completion, Message, Usage
from app.core.prompts import NOT_IN_DOCS

ProviderFactory = Callable[[], "ProviderLLM"]


class ProviderLLM:
    """A single provider. ``model`` here is the provider's own model id."""

    def complete(
        self, system: str, messages: Sequence[Message], *, model: str, max_tokens: int
    ) -> Completion:
        raise NotImplementedError


class RouterLLM:
    """Implements the ``LLM`` port by routing an alias to a provider."""

    def __init__(
        self, models: Mapping[str, str], default: str, factories: Mapping[str, ProviderFactory]
    ) -> None:
        self.models = dict(models)
        self.default = default
        self._factories = factories
        self._providers: dict[str, ProviderLLM] = {}

    def complete(
        self, system: str, messages: Sequence[Message], *, model: str | None, max_tokens: int
    ) -> Completion:
        alias = model or self.default
        target = self.models.get(alias)
        if target is None:
            raise ValidationError(f"unknown model {alias!r}")
        provider_name, _, model_id = target.partition(":")
        provider = self._provider(provider_name)
        completion = provider.complete(system, messages, model=model_id, max_tokens=max_tokens)
        return completion.model_copy(update={"model": alias})

    def _provider(self, name: str) -> ProviderLLM:
        if name not in self._providers:
            factory = self._factories.get(name)
            if factory is None:
                raise ValidationError(f"model provider {name!r} is not available in this runtime")
            self._providers[name] = factory()
        return self._providers[name]


class ExtractiveLLM(ProviderLLM):
    """No language model: returns the best passages verbatim with citations.

    Lets Ask AI work offline and keeps e2e tests deterministic.
    """

    _PASSAGE = re.compile(r"\[(\d+)\] (.*?)\n<passage>\n(.*?)\n</passage>", re.S)

    def complete(
        self, system: str, messages: Sequence[Message], *, model: str, max_tokens: int
    ) -> Completion:
        last = messages[-1].content if messages else ""
        passages = self._PASSAGE.findall(last)
        if not passages:
            return Completion(text=NOT_IN_DOCS, model=model or "extractive")
        lines = ["No language model is configured, so here are the most relevant passages:", ""]
        for n, path, text in passages[:3]:
            excerpt = " ".join(text.split())[:300]
            lines.append(f"- **{path}**: {excerpt} [{n}]")
        return Completion(text="\n".join(lines), model=model or "extractive")


class OllamaLLM(ProviderLLM):
    def __init__(self, base_url: str, timeout: float = 120.0) -> None:
        self._client = httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout)

    def complete(
        self, system: str, messages: Sequence[Message], *, model: str, max_tokens: int
    ) -> Completion:
        payload = {
            "model": model,
            "stream": False,
            "options": {"num_predict": max_tokens, "temperature": 0.2},
            "messages": [{"role": "system", "content": system}]
            + [m.model_dump() for m in messages],
        }
        try:
            response = self._client.post("/api/chat", json=payload)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise UpstreamError(
                f"Ollama request failed ({type(exc).__name__}); is `ollama serve` running?"
            ) from exc
        data = response.json()
        usage = Usage(
            input_tokens=data.get("prompt_eval_count", 0), output_tokens=data.get("eval_count", 0)
        )
        return Completion(text=data["message"]["content"], model=model, usage=usage)


class AnthropicLLM(ProviderLLM):
    def __init__(self, api_key: str) -> None:
        import anthropic

        self._client = anthropic.Anthropic(api_key=api_key)

    def complete(
        self, system: str, messages: Sequence[Message], *, model: str, max_tokens: int
    ) -> Completion:
        # No sampling params: the current API version rejects temperature/top_p/top_k.
        # Haiku 5.5 thinks by default; a short cited answer does not need it, and thinking
        # would spend the small MAX_OUTPUT_TOKENS budget.
        extra: dict[str, Any] = {}
        if model.startswith("claude-haiku-5"):
            extra["thinking"] = {"type": "disabled"}
        response = self._client.messages.create(
            model=model,
            system=system,
            max_tokens=max_tokens,
            messages=cast(Any, [{"role": m.role, "content": m.content} for m in messages]),
            **extra,
        )
        text = "".join(getattr(block, "text", "") for block in response.content)
        usage = Usage(
            input_tokens=response.usage.input_tokens, output_tokens=response.usage.output_tokens
        )
        return Completion(text=text, model=model, usage=usage)


class BedrockLLM(ProviderLLM):
    """Bedrock Converse API. ``model`` is a model id or inference-profile id."""

    def __init__(self, client: Any) -> None:
        self._client = client

    @staticmethod
    def _inference_config(model: str, max_tokens: int) -> dict[str, Any]:
        config: dict[str, Any] = {"maxTokens": max_tokens}
        if ".anthropic." not in model and not model.startswith("anthropic."):
            config["temperature"] = 0.2  # Claude models on new API versions reject sampling params
        return config

    def complete(
        self, system: str, messages: Sequence[Message], *, model: str, max_tokens: int
    ) -> Completion:
        try:
            response = self._client.converse(
                modelId=model,
                system=[{"text": system}],
                messages=[{"role": m.role, "content": [{"text": m.content}]} for m in messages],
                inferenceConfig=self._inference_config(model, max_tokens),
            )
        except Exception as exc:  # botocore ClientError and friends
            code = getattr(exc, "response", {}).get("Error", {}).get("Code", type(exc).__name__)
            raise UpstreamError(f"Bedrock converse failed: {code}") from exc
        content = response["output"]["message"]["content"]
        text = "".join(part.get("text", "") for part in content)
        raw = response.get("usage", {})
        usage = Usage(
            input_tokens=raw.get("inputTokens", 0), output_tokens=raw.get("outputTokens", 0)
        )
        return Completion(text=text, model=model, usage=usage)
