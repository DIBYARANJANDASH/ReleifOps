import { useState, type ReactNode } from "react";

import type { PriorityBand } from "../api/types";

export const label = (value: string) =>
  value.charAt(0).toUpperCase() + value.slice(1).replaceAll("_", " ");

export const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString() : "Unknown");

export function ErrorNote({ error }: { error: Error | null }) {
  if (!error) return null;
  return (
    <p role="alert" className="rounded border border-red-700 bg-red-50 p-2 text-sm text-red-900">
      {error.message}
    </p>
  );
}

// Status is always carried by a symbol and words; color only reinforces it.
const STATUS: Record<string, [string, string]> = {
  reported: ["✎", "border-slate-500 bg-slate-50"],
  extracted: ["⚙", "border-violet-700 bg-violet-50"],
  estimated: ["≈", "border-slate-500 bg-slate-50"],
  unverified: ["?", "border-amber-700 bg-amber-50"],
  verified: ["✓", "border-green-800 bg-green-50"],
  disputed: ["!", "border-orange-700 bg-orange-50"],
  rejected: ["✕", "border-red-800 bg-red-50"],
};

export function Badge({ value }: { value: string }) {
  const [symbol, style] = STATUS[value] ?? ["•", "border-slate-500 bg-slate-50"];
  return (
    <span className={`inline-flex gap-1 rounded-full border px-2 text-xs font-medium ${style}`}>
      <span aria-hidden>{symbol}</span>
      {label(value)}
    </span>
  );
}

export const BAND_LETTER: Record<PriorityBand, string> = {
  critical: "C", high: "H", medium: "M", low: "L", unassessed: "?",
};

export function Priority({ band }: { band: PriorityBand }) {
  return (
    <span className="text-xs font-semibold">
      <span aria-hidden>[{BAND_LETTER[band]}] </span>
      {label(band)} priority
    </span>
  );
}

export function Fact({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-slate-600">{name}</dt>
      <dd>{children ?? <em className="text-slate-600">Unknown</em>}</dd>
    </div>
  );
}

/** A consequential action: choose it, give a reason, then confirm. */
export function Confirm({ title, explain, onConfirm, disabled }: {
  title: string;
  explain: string;
  onConfirm: (reason: string) => Promise<unknown>;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  if (!open) {
    return (
      <button type="button" className="btn" disabled={disabled} onClick={() => setOpen(true)}>
        {title}
      </button>
    );
  }
  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await onConfirm(reason.trim());
      setOpen(false);
      setReason("");
    } catch (e) {
      setError(e as Error);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div role="group" aria-label={title} className="w-full space-y-2 rounded border-2 border-blue-800 p-3">
      <p className="text-sm"><strong>{title}.</strong> {explain}</p>
      <label className="field">
        Reason (recorded with your name)
        <textarea rows={2} maxLength={2000} value={reason} onChange={(e) => setReason(e.target.value)} />
      </label>
      <ErrorNote error={error} />
      <div className="flex gap-2">
        <button type="button" className="btn btn-primary" disabled={busy || reason.trim().length < 3} onClick={submit}>
          Confirm
        </button>
        <button type="button" className="btn" onClick={() => setOpen(false)}>Cancel</button>
      </div>
    </div>
  );
}
