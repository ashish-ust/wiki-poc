import { useState, type SyntheticEvent, type ReactNode } from "react";
import { Link } from "react-router";
import { useMutation } from "@tanstack/react-query";
import { api, unwrap, type Schemas } from "../api/client";
import { useConfig } from "../auth/AuthContext";
import styles from "./AskPanel.module.css";

interface Turn {
  question: string;
  result: Schemas["AskResult"] | null;
  error?: string;
}

/** Turn "[1]" markers in an answer into links to the cited page and heading. */
export function renderAnswer(answer: string, citations: Schemas["Citation"][]): ReactNode[] {
  const byN = new Map(citations.map((c) => [c.n, c]));
  return answer.split(/(\[\d+\])/g).map((part, i) => {
    const m = /^\[(\d+)\]$/.exec(part);
    const cite = m ? byN.get(Number(m[1])) : undefined;
    return cite ? (
      <Link key={i} to={cite.url} className={styles.cite} title={cite.path}>
        {part}
      </Link>
    ) : (
      <span key={i}>{part}</span>
    );
  });
}

export function AskPanel({ spaceKey, onClose }: { spaceKey: string | null; onClose: () => void }) {
  const config = useConfig();
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [model, setModel] = useState(config.defaultModel);
  const [thisSpace, setThisSpace] = useState(Boolean(spaceKey));

  const ask = useMutation({
    mutationFn: (q: string) => {
      const history: Schemas["Message"][] = turns.flatMap((t) =>
        t.result
          ? [
              { role: "user", content: t.question },
              { role: "assistant", content: t.result.answer },
            ]
          : [],
      );
      return unwrap(
        api.POST("/api/v1/ask", {
          body: {
            question: q,
            history: history.slice(-6),
            model: model || null,
            spaces: thisSpace && spaceKey ? [spaceKey] : null,
          },
        }),
      );
    },
  });

  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    const q = question.trim();
    if (!q || ask.isPending) return;
    setQuestion("");
    const index = turns.length;
    setTurns((t) => [...t, { question: q, result: null }]);
    ask.mutate(q, {
      onSuccess: (result) =>
        setTurns((t) => t.map((turn, i) => (i === index ? { ...turn, result } : turn))),
      onError: (error) =>
        setTurns((t) =>
          t.map((turn, i) => (i === index ? { ...turn, error: error.message } : turn)),
        ),
    });
  };

  return (
    <aside className={styles.panel} aria-label="Ask AI" data-print="hide">
      <div className={styles.head}>
        <strong>✨ Ask AI</strong>
        <button type="button" className="link" onClick={onClose} aria-label="Close Ask AI">
          ✕
        </button>
      </div>
      <div className={styles.controls}>
        {config.models.length > 0 && (
          <select aria-label="Model" value={model} onChange={(e) => setModel(e.target.value)}>
            {config.models.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        )}
        {spaceKey && (
          <label className="row">
            <input
              type="checkbox"
              checked={thisSpace}
              onChange={(e) => setThisSpace(e.target.checked)}
            />
            Only {spaceKey}
          </label>
        )}
      </div>
      <div className={styles.log} aria-live="polite">
        {turns.length === 0 && (
          <p className="muted">Ask a question about your docs. Answers cite the pages they use.</p>
        )}
        {turns.map((t, i) => (
          <div key={i} className={styles.turn}>
            <div className={styles.q}>{t.question}</div>
            {t.error && <div className="error">{t.error}</div>}
            {!t.result && !t.error && <div className="muted">Thinking…</div>}
            {t.result && (
              <div className={styles.a} data-testid="ask-answer">
                {!t.result.covered && (
                  <div className={styles.notCovered}>Not covered by the docs</div>
                )}
                <div className={styles.answer}>
                  {renderAnswer(t.result.answer, t.result.citations)}
                </div>
                {t.result.citations.length > 0 && (
                  <ol className={styles.citations} data-testid="ask-citations">
                    {t.result.citations.map((c) => (
                      <li key={c.n} value={c.n}>
                        <Link to={c.url}>{c.title}</Link>
                        <div className="muted">{c.path}</div>
                      </li>
                    ))}
                  </ol>
                )}
                <div className={styles.meta}>
                  {t.result.model} · {t.result.input_tokens}+{t.result.output_tokens} tokens
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
      <form className={styles.form} onSubmit={submit}>
        <textarea
          aria-label="Question"
          placeholder="How do I…?"
          value={question}
          rows={2}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) submit(e);
          }}
        />
        <button type="submit" className="primary" disabled={ask.isPending || !question.trim()}>
          Ask
        </button>
      </form>
    </aside>
  );
}
