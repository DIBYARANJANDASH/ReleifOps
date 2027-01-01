import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { api } from "../api/client";
import { ROLES, type AuditEntry, type Role, type UserRow } from "../api/types";
import { Confirm, ErrorNote, label, when } from "../components/ui";

function RolePicker({ value, onChange }: { value: Role[]; onChange: (roles: Role[]) => void }) {
  return (
    <fieldset className="flex flex-wrap gap-3 text-sm">
      <legend className="font-medium">Roles</legend>
      {ROLES.map((role) => (
        <label key={role} className="flex items-center gap-1">
          <input type="checkbox" className="w-auto" checked={value.includes(role)}
            onChange={(e) => onChange(e.target.checked ? [...value, role] : value.filter((r) => r !== role))} />
          {label(role)}
        </label>
      ))}
    </fieldset>
  );
}

function Member({ user }: { user: UserRow }) {
  const client = useQueryClient();
  const [roles, setRoles] = useState(user.roles);
  const [password, setPassword] = useState("");
  const patch = (body: object) => async (reason: string) => {
    await api(`/admin/users/${user.id}`, { method: "PATCH", body: { ...body, reason } });
    setPassword("");
    await client.invalidateQueries({ queryKey: ["admin"] });
  };
  return (
    <li className="card space-y-2">
      <h2>{user.display_name} <span className="text-sm font-normal">{user.email}</span></h2>
      {!user.active && <strong className="text-sm">Deactivated</strong>}
      <RolePicker value={roles} onChange={setRoles} />
      <div className="flex flex-wrap items-end gap-2">
        <Confirm title="Save roles" disabled={roles.length === 0} explain="Takes effect immediately." onConfirm={patch({ roles })} />
        <Confirm title={user.active ? "Deactivate" : "Reactivate"}
          explain={user.active ? "They are signed out and cannot sign in." : "They can sign in again."}
          onConfirm={patch({ active: !user.active })} />
        <label className="field">Temporary password (12+ characters)
          <input type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        <Confirm title="Reset password" disabled={password.length < 12} explain="Their sessions end. Give them the password privately." onConfirm={patch({ password })} />
      </div>
    </li>
  );
}

function NewMember() {
  const client = useQueryClient();
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [roles, setRoles] = useState<Role[]>(["volunteer"]);
  const [error, setError] = useState<Error | null>(null);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    try {
      await api("/admin/users", { method: "POST", body: { email, display_name: name, password, roles, reason: "Added by administrator" } });
      setEmail(""); setName(""); setPassword("");
      await client.invalidateQueries({ queryKey: ["admin"] });
    } catch (e) {
      setError(e as Error);
    }
  };
  return (
    <form onSubmit={submit} aria-label="Add user" className="card space-y-2">
      <h2>Add user</h2>
      <label className="field">Name<input required value={name} onChange={(e) => setName(e.target.value)} /></label>
      <label className="field">Email<input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
      <label className="field">Initial password (12+ characters)
        <input type="password" autoComplete="new-password" required minLength={12} value={password} onChange={(e) => setPassword(e.target.value)} />
      </label>
      <RolePicker value={roles} onChange={setRoles} />
      <ErrorNote error={error} />
      <button className="btn btn-primary" disabled={roles.length === 0}>Add user</button>
    </form>
  );
}

export function Administration() {
  const users = useQuery({ queryKey: ["admin", "users"], queryFn: () => api<UserRow[]>("/admin/users?limit=200") });
  const audit = useQuery({ queryKey: ["admin", "audit"], queryFn: () => api<AuditEntry[]>("/admin/audit-events?limit=100") });
  const name = (id: string) => users.data?.find((u) => u.id === id)?.display_name ?? id.slice(0, 8);
  return (
    <div className="mx-auto max-w-5xl space-y-3">
      <h1>Administration</h1>
      <ErrorNote error={users.error ?? audit.error} />
      <div className="grid gap-3 lg:grid-cols-[1fr_20rem]">
        <ul aria-label="Users" className="space-y-2">
          {users.data?.map((u) => <Member key={`${u.id}-${u.roles.join()}-${u.active}`} user={u} />)}
        </ul>
        <NewMember />
      </div>
      <section className="card overflow-x-auto">
        <h2>Audit log (latest 100)</h2>
        <table className="w-full text-left text-xs">
          <thead><tr><th>When</th><th>Who</th><th>Action</th><th>Result</th><th>Reason</th></tr></thead>
          <tbody>
            {audit.data?.map((e) => (
              <tr key={e.id} className="border-t border-slate-200 align-top">
                <td>{when(e.occurred_at)}</td><td>{name(e.actor_id)}</td><td>{e.action}</td>
                <td className="max-w-xs break-words">{e.new_state}</td><td>{e.reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
