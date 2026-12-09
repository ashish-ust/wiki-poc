import { useState, type SyntheticEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap, type Schemas } from "../../api/client";
import { keys } from "../../api/queries";

const ROLES: Schemas["Role"][] = ["viewer", "editor", "admin"];

export function Members({ spaceKey }: { spaceKey: string }) {
  const client = useQueryClient();
  const members = useQuery({
    queryKey: keys.members(spaceKey),
    queryFn: () =>
      unwrap(api.GET("/api/v1/spaces/{key}/members", { params: { path: { key: spaceKey } } })),
  });
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Schemas["Role"]>("viewer");
  const refresh = () => client.invalidateQueries({ queryKey: keys.members(spaceKey) });
  const put = useMutation({
    mutationFn: (body: { email: string; role: Schemas["Role"] }) =>
      unwrap(
        api.PUT("/api/v1/spaces/{key}/members", { params: { path: { key: spaceKey } }, body }),
      ),
    onSuccess: () => setEmail(""),
    onSettled: refresh,
  });
  const remove = useMutation({
    mutationFn: (userId: string) =>
      unwrap(
        api.DELETE("/api/v1/spaces/{key}/members/{user_id}", {
          params: { path: { key: spaceKey, user_id: userId } },
        }),
      ),
    onSettled: refresh,
  });
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    if (email.trim()) put.mutate({ email: email.trim(), role });
  };
  return (
    <section className="stack">
      <h2>Members</h2>
      <table className="grid">
        <thead>
          <tr>
            <th>Name</th>
            <th>Email</th>
            <th>Role</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {(members.data ?? []).map((m) => (
            <tr key={m.user_id}>
              <td>{m.name}</td>
              <td>{m.email}</td>
              <td>
                <select
                  aria-label={`Role for ${m.email}`}
                  value={m.role}
                  onChange={(e) =>
                    put.mutate({ email: m.email, role: e.target.value as Schemas["Role"] })
                  }
                >
                  {ROLES.map((r) => (
                    <option key={r}>{r}</option>
                  ))}
                </select>
              </td>
              <td>
                <button type="button" className="danger" onClick={() => remove.mutate(m.user_id)}>
                  Remove
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <form className="row" onSubmit={submit}>
        <input
          type="email"
          placeholder="person@example.com"
          aria-label="Member email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <select
          aria-label="New member role"
          value={role}
          onChange={(e) => setRole(e.target.value as Schemas["Role"])}
        >
          {ROLES.map((r) => (
            <option key={r}>{r}</option>
          ))}
        </select>
        <button type="submit" disabled={put.isPending}>
          Add member
        </button>
      </form>
      {(put.error ?? remove.error) && (
        <div className="error">{(put.error ?? remove.error)?.message}</div>
      )}
    </section>
  );
}
