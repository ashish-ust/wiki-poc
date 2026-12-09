import { useState, type SyntheticEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "../api/client";
import { keys } from "../api/queries";

/** Local runtime only: list and create users (Cognito manages users on AWS). */
export function AdminUsers() {
  const client = useQueryClient();
  const users = useQuery({
    queryKey: keys.users,
    queryFn: () => unwrap(api.GET("/api/v1/admin/users")),
  });
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [isAdmin, setIsAdmin] = useState(false);
  const create = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/admin/users", {
          body: { email, name, password: password || null, is_admin: isAdmin },
        }),
      ),
    onSuccess: () => {
      setEmail("");
      setName("");
      setPassword("");
      void client.invalidateQueries({ queryKey: keys.users });
    },
  });
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    create.mutate();
  };
  return (
    <div className="stack">
      <h1 style={{ margin: 0 }}>Users</h1>
      {users.error && <div className="error">{users.error.message}</div>}
      <table className="grid">
        <thead>
          <tr>
            <th>Name</th>
            <th>Email</th>
            <th>Admin</th>
          </tr>
        </thead>
        <tbody>
          {(users.data ?? []).map((u) => (
            <tr key={u.id}>
              <td>{u.name}</td>
              <td>{u.email}</td>
              <td>{u.is_admin ? "yes" : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <form className="stack" style={{ maxWidth: 420 }} onSubmit={submit}>
        <h2 style={{ margin: 0 }}>Add a user</h2>
        <input
          type="email"
          required
          placeholder="Email"
          aria-label="Email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <input
          required
          placeholder="Name"
          aria-label="Name"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <input
          type="password"
          placeholder="Password (10+ characters)"
          aria-label="Password"
          minLength={10}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <label className="row">
          <input type="checkbox" checked={isAdmin} onChange={(e) => setIsAdmin(e.target.checked)} />{" "}
          Site admin
        </label>
        {create.error && <div className="error">{create.error.message}</div>}
        <button type="submit" className="primary" disabled={create.isPending}>
          Create user
        </button>
      </form>
    </div>
  );
}
