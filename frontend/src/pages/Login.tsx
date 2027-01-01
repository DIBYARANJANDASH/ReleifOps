import { useState, type FormEvent } from "react";

import { api, ApiError } from "../api/client";
import type { Me } from "../api/types";
import { ErrorNote } from "../components/ui";

interface Organization { id: string; name: string }

export function Login({ onSignedIn }: { onSignedIn: (me: Me) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [organizationId, setOrganizationId] = useState("");
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const body = { email, password, organization_id: organizationId || null };
      onSignedIn(await api<Me>("/auth/login", { method: "POST", body }));
    } catch (e) {
      const choices = (e as ApiError).details?.organizations as Organization[] | undefined;
      if (choices) {
        setOrganizations(choices);
        setOrganizationId(choices[0].id);
      }
      setError(e as Error);
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="mx-auto mt-16 max-w-sm p-4">
      <form onSubmit={submit} className="card space-y-3">
        <h1>Sign in to ReliefOps</h1>
        <label className="field">Email
          <input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="field">Password
          <input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        {organizations.length > 0 && (
          <label className="field">Organization
            <select value={organizationId} onChange={(e) => setOrganizationId(e.target.value)}>
              {organizations.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
            </select>
          </label>
        )}
        <ErrorNote error={error} />
        <button className="btn btn-primary w-full" disabled={busy}>Sign in</button>
      </form>
    </main>
  );
}
