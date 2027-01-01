import { useState, type FormEvent } from "react";

import { api } from "../api/client";
import { ErrorNote } from "./ui";

export function ChangePassword() {
  const [open, setOpen] = useState(false);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    try {
      await api("/auth/password", { method: "POST", body: { current_password: current, new_password: next } });
      setCurrent(""); setNext(""); setDone(true);
    } catch (e) {
      setError(e as Error);
    }
  };
  return (
    <div className="relative">
      <button className="btn" aria-expanded={open} onClick={() => { setOpen(!open); setDone(false); }}>Password</button>
      {open && (
        <form onSubmit={submit} aria-label="Change password" className="card absolute right-0 z-10 w-72 space-y-2 shadow-lg">
          <label className="field">Current password
            <input type="password" autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} />
          </label>
          <label className="field">New password (12+ characters)
            <input type="password" autoComplete="new-password" required minLength={12} value={next} onChange={(e) => setNext(e.target.value)} />
          </label>
          <ErrorNote error={error} />
          {done && <p role="status" className="text-sm">Password changed. Other sessions were signed out.</p>}
          <button className="btn btn-primary">Change</button>
        </form>
      )}
    </div>
  );
}
