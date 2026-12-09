import { useState, type SyntheticEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap, type Schemas } from "../api/client";
import { keys, useSpaces } from "../api/queries";
import { formatDate } from "../lib/format";

type Scope = Schemas["Scope"];

function CreatedSecret({ token, onDone }: { token: Schemas["CreatedToken"]; onDone: () => void }) {
  const [copied, setCopied] = useState(false);
  return (
    <div
      className="stack"
      style={{ padding: 16, border: "2px solid var(--success)", borderRadius: 8 }}
    >
      <strong>Copy your token now. It will not be shown again.</strong>
      <div className="row">
        <code data-testid="token-secret" style={{ wordBreak: "break-all" }}>
          {token.secret}
        </code>
        <button
          type="button"
          onClick={() =>
            void navigator.clipboard.writeText(token.secret).then(() => setCopied(true))
          }
        >
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <button type="button" onClick={onDone}>
        Done
      </button>
    </div>
  );
}

export function TokensPage() {
  const client = useQueryClient();
  const spaces = useSpaces();
  const tokens = useQuery({
    queryKey: keys.tokens,
    queryFn: () => unwrap(api.GET("/api/v1/tokens")),
  });
  const [name, setName] = useState("");
  const [scopes, setScopes] = useState<Scope[]>(["read"]);
  const [spaceKeys, setSpaceKeys] = useState<string[]>([]);
  const [days, setDays] = useState("90");
  const [created, setCreated] = useState<Schemas["CreatedToken"] | null>(null);

  const create = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/tokens", {
          body: {
            name,
            scopes,
            spaces: spaceKeys.length ? spaceKeys : null,
            expires_in_days: days ? Number(days) : null,
          },
        }),
      ),
    onSuccess: (t) => {
      setCreated(t);
      setName("");
      void client.invalidateQueries({ queryKey: keys.tokens });
    },
  });
  const revoke = useMutation({
    mutationFn: (id: string) =>
      unwrap(api.DELETE("/api/v1/tokens/{token_id}", { params: { path: { token_id: id } } })),
    onSettled: () => client.invalidateQueries({ queryKey: keys.tokens }),
  });

  const toggleScope = (s: Scope) =>
    setScopes((cur) => (cur.includes(s) ? cur.filter((x) => x !== s) : [...cur, s]));
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    if (name.trim() && scopes.length) create.mutate();
  };

  return (
    <div className="stack">
      <h1 style={{ margin: 0 }}>API tokens</h1>
      <p className="muted">
        Personal access tokens let agents and scripts use the REST API and the MCP server as you.
        Limit them to the scopes and spaces they need.
      </p>
      {created ? (
        <CreatedSecret token={created} onDone={() => setCreated(null)} />
      ) : (
        <form onSubmit={submit} className="stack" style={{ maxWidth: 520 }}>
          <label className="stack" style={{ gap: 4 }}>
            Name
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="claude-desktop"
              required
            />
          </label>
          <div className="row">
            Scopes:
            {(["read", "write"] as Scope[]).map((s) => (
              <label key={s} className="row">
                <input
                  type="checkbox"
                  checked={scopes.includes(s)}
                  onChange={() => toggleScope(s)}
                />{" "}
                {s}
              </label>
            ))}
          </div>
          <label className="stack" style={{ gap: 4 }}>
            Spaces (none selected = all your spaces)
            <select
              multiple
              aria-label="Token spaces"
              value={spaceKeys}
              onChange={(e) => setSpaceKeys(Array.from(e.target.selectedOptions, (o) => o.value))}
            >
              {(spaces.data ?? []).map((s) => (
                <option key={s.key} value={s.key}>
                  {s.key} — {s.name}
                </option>
              ))}
            </select>
          </label>
          <label className="row">
            Expires in
            <select aria-label="Expiry" value={days} onChange={(e) => setDays(e.target.value)}>
              <option value="7">7 days</option>
              <option value="30">30 days</option>
              <option value="90">90 days</option>
              <option value="365">1 year</option>
              <option value="">Never</option>
            </select>
          </label>
          {create.error && <div className="error">{create.error.message}</div>}
          <button
            type="submit"
            className="primary"
            disabled={!name.trim() || !scopes.length || create.isPending}
          >
            Create token
          </button>
        </form>
      )}
      <table className="grid">
        <thead>
          <tr>
            <th>Name</th>
            <th>Prefix</th>
            <th>Scopes</th>
            <th>Spaces</th>
            <th>Created</th>
            <th>Last used</th>
            <th>Expires</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {(tokens.data ?? []).map((t) => (
            <tr key={t.id}>
              <td>{t.name}</td>
              <td>
                <code>{t.prefix}…</code>
              </td>
              <td>{t.scopes.join(", ")}</td>
              <td>{t.space_keys?.join(", ") ?? "all"}</td>
              <td>{formatDate(t.created_at)}</td>
              <td>{formatDate(t.last_used_at)}</td>
              <td>{t.expires_at ? formatDate(t.expires_at) : "never"}</td>
              <td>
                <button
                  type="button"
                  className="danger"
                  onClick={() => window.confirm(`Revoke ${t.name}?`) && revoke.mutate(t.id)}
                >
                  Revoke
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
