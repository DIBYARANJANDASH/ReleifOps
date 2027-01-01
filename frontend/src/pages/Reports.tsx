import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";

import { api } from "../api/client";
import type { GeoPoint, Report } from "../api/types";
import { MapView } from "../components/Map";
import { Badge, ErrorNote, when } from "../components/ui";

function upload(reportId: string, file: File) {
  const form = new FormData();
  form.append("file", file);
  return api(`/reports/${reportId}/evidence`, { method: "POST", body: form });
}

function ReportForm({ onSaved }: { onSaved: () => void }) {
  const [text, setText] = useState("");
  const [place, setPlace] = useState("");
  const [observed, setObserved] = useState("");
  const [point, setPoint] = useState<GeoPoint | null>(null);
  const [showMap, setShowMap] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const [pending, setPending] = useState<{ reportId: string; files: File[] } | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);
  // The same content keeps the same key, so retrying after a lost reply cannot duplicate it.
  const attempt = useRef<{ body: string; key: string } | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  const locate = () => {
    setError(null);
    navigator.geolocation?.getCurrentPosition(
      ({ coords }) => setPoint({ latitude: coords.latitude, longitude: coords.longitude }),
      () => setError(new Error("Could not get your location. Pick it on the map or describe it.")),
    );
  };

  const sendFiles = async (reportId: string, queue: File[]) => {
    const failed: File[] = [];
    const problems: string[] = [];
    for (const file of queue) {
      try {
        await upload(reportId, file);
      } catch (e) {
        failed.push(file);
        problems.push(`${file.name}: ${(e as Error).message}`);
      }
    }
    setPending(failed.length ? { reportId, files: failed } : null);
    if (problems.length) setError(new Error(`Report saved, but files failed. ${problems.join(" ")}`));
    onSaved();
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setMessage("");
    const body = {
      text,
      location: point,
      location_description: place.trim() || null,
      observed_at: observed ? new Date(observed).toISOString() : null,
    };
    const fingerprint = JSON.stringify(body);
    if (attempt.current?.body !== fingerprint) {
      attempt.current = { body: fingerprint, key: crypto.randomUUID() };
    }
    try {
      const report = await api<Report>("/reports", {
        method: "POST", body, headers: { "Idempotency-Key": attempt.current.key },
      });
      attempt.current = null;
      setText(""); setPlace(""); setObserved(""); setPoint(null); setShowMap(false);
      const queue = files;
      setFiles([]);
      if (fileInput.current) fileInput.current.value = "";
      setMessage("Report received. It is unverified until a coordinator reviews it.");
      await sendFiles(report.id, queue);
    } catch (e) {
      setError(e as Error);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="card space-y-3">
      <h1>Submit a report</h1>
      <p className="text-sm">If someone is in immediate danger, call your local emergency number. This form does not dispatch help.</p>
      <label className="field">What is happening?
        <textarea rows={5} required maxLength={10000} value={text} onChange={(e) => setText(e.target.value)} />
      </label>
      <label className="field">Where? (landmark or address)
        <input maxLength={500} value={place} onChange={(e) => setPlace(e.target.value)} />
      </label>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <button type="button" className="btn" onClick={locate}>Use my location</button>
        <button type="button" className="btn" onClick={() => setShowMap(!showMap)}>
          {showMap ? "Hide map" : "Pick on map"}
        </button>
        {point && (
          <>
            <span>{point.latitude.toFixed(5)}, {point.longitude.toFixed(5)}</span>
            <button type="button" className="btn" onClick={() => setPoint(null)}>Remove</button>
          </>
        )}
      </div>
      {showMap && (
        <MapView className="h-64" onPick={setPoint} selectedId={point ? "picked" : null}
          pins={point ? [{ id: "picked", point, letter: "•", title: "Report location" }] : []} />
      )}
      <label className="field">When did you see it? (optional)
        <input type="datetime-local" value={observed} onChange={(e) => setObserved(e.target.value)} />
      </label>
      <label className="field">Photos or documents (JPEG, PNG, WebP, PDF, text; 10 MB each)
        <input ref={fileInput} type="file" multiple accept="image/jpeg,image/png,image/webp,application/pdf,text/plain"
          onChange={(e) => setFiles([...(e.target.files ?? [])])} />
      </label>
      {message && <p role="status" className="rounded border border-green-800 bg-green-50 p-2 text-sm">{message}</p>}
      <ErrorNote error={error} />
      {pending && (
        <button type="button" className="btn" onClick={() => { setError(null); sendFiles(pending.reportId, pending.files); }}>
          Retry {pending.files.length} file(s)
        </button>
      )}
      <button className="btn btn-primary" disabled={busy || !text.trim()}>
        {busy ? "Sending…" : "Send report"}
      </button>
    </form>
  );
}

export function Reports() {
  const client = useQueryClient();
  const reports = useQuery({
    queryKey: ["reports"],
    queryFn: () => api<Report[]>("/reports?limit=50"),
    refetchInterval: 15_000,
  });
  return (
    <div className="mx-auto grid max-w-5xl gap-4 lg:grid-cols-2">
      <ReportForm onSaved={() => client.invalidateQueries({ queryKey: ["reports"] })} />
      <section className="space-y-2">
        <h2>Recent reports</h2>
        <ErrorNote error={reports.error} />
        {reports.data?.length === 0 && <p className="text-sm">No reports yet.</p>}
        {reports.data?.map((r) => (
          <article key={r.id} className="card space-y-1">
            <div className="flex justify-between gap-2"><Badge value={r.status} /><span className="text-xs">{when(r.created_at)}</span></div>
            <p className="whitespace-pre-wrap text-sm">{r.text}</p>
          </article>
        ))}
      </section>
    </div>
  );
}
