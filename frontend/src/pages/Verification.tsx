import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";

import { api } from "../api/client";
import { ACCESS, DAMAGES, INCIDENT_TYPES, URGENCIES, type Analysis, type Duplicate,
  type Incident, type IncidentFields, type Report } from "../api/types";
import { Badge, Confirm, ErrorNote, label, when } from "../components/ui";
import { ReportSource } from "./IncidentDetail";

const QUEUES = { open: ["needs_review", "failed", "clarification_requested"], rejected: ["rejected"] };

function Choice({ name, value, options, onChange }: {
  name: string; value: string | null; options: readonly string[]; onChange: (v: string | null) => void;
}) {
  return (
    <label className="field">{name}
      <select value={value ?? ""} onChange={(e) => onChange(e.target.value || null)}>
        <option value="">Unknown</option>
        {options.map((o) => <option key={o} value={o}>{label(o)}</option>)}
      </select>
    </label>
  );
}

function Candidate({ match }: { match: Duplicate }) {
  return (
    <p className="text-xs">
      Similarity {Math.round(match.similarity * 100)}%
      {match.distance_m !== null && ` · about ${Math.round(match.distance_m)} m apart (estimated)`}
      {match.hours_apart !== null && ` · ${match.hours_apart.toFixed(1)} h apart`}
      {match.conflicts.map((c) => (
        <strong key={c.field} className="block">
          Conflict in {label(c.field).toLowerCase()}: this report says {label(c.subject_value)}, the other says {label(c.candidate_value)}
        </strong>
      ))}
    </p>
  );
}

function Workspace({ report, analysis, done }: { report: Report; analysis: Analysis; done: () => Promise<unknown> }) {
  const draft = analysis.draft;
  const [facts, setFacts] = useState<IncidentFields>({
    incident_type: draft?.incident_type ?? null,
    description: draft?.description ?? report.text,
    location: report.location,
    location_description: draft?.location_description ?? report.location_description,
    observed_at: report.observed_at,
    people_affected: draft?.people_affected ?? null,
    urgency: draft?.urgency ?? null,
    damage: draft?.damage ?? null,
    access: draft?.access ?? null,
  });
  const set = (change: Partial<IncidentFields>) => setFacts({ ...facts, ...change });
  const incidents = useQuery({ queryKey: ["incidents"], queryFn: () => api<Incident[]>("/incidents?limit=200") });
  const [linkTo, setLinkTo] = useState("");

  const review = (action: string, extra: object = {}) => async (reason: string) => {
    await api(`/reports/${report.id}/review`, { method: "POST", body: { action, reason, ...extra } });
    await done();
  };

  if (report.status === "rejected") {
    return <Confirm title="Reopen report" explain="The report returns to the review queue." onConfirm={review("reopen")} />;
  }
  const describe = (id: string) => incidents.data?.find((i) => i.id === id);

  return (
    <div className="space-y-4">
      <section className="card space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h2>{draft ? "Extracted details" : "Enter details"}</h2>
          {draft && <><Badge value="extracted" /><span className="text-xs">by {analysis.provider}, {when(analysis.analysed_at)}</span></>}
        </div>
        {analysis.outcome === "failed" && <p role="alert" className="text-sm">Automatic extraction failed. Fill in the details from the report.</p>}
        {draft?.quality_flags.map((flag) => (
          <p key={flag} role="alert" className="rounded border border-orange-700 bg-orange-50 p-2 text-sm">
            Warning: {label(flag)}. Check the original report carefully.
          </p>
        ))}
        {draft && <p className="text-sm">Machine suggestions can be wrong. Compare with the original and correct them.</p>}
        {analysis.missing_information.length > 0 && (
          <p className="text-sm"><strong>Missing:</strong> {analysis.missing_information.map(label).join(", ")}</p>
        )}
        {analysis.unanalysed_evidence_ids.length > 0 && (
          <p className="text-sm"><strong>{analysis.unanalysed_evidence_ids.length} evidence file(s) were not read automatically.</strong> Open them yourself.</p>
        )}
        <div className="grid grid-cols-2 gap-2">
          <Choice name="Incident type" value={facts.incident_type} options={INCIDENT_TYPES} onChange={(v) => set({ incident_type: v })} />
          <Choice name="Urgency" value={facts.urgency} options={URGENCIES} onChange={(v) => set({ urgency: v })} />
          <Choice name="Damage" value={facts.damage} options={DAMAGES} onChange={(v) => set({ damage: v })} />
          <Choice name="Access" value={facts.access} options={ACCESS} onChange={(v) => set({ access: v })} />
          <label className="field">People affected
            <input type="number" min={0} placeholder="Unknown" value={facts.people_affected ?? ""}
              onChange={(e) => set({ people_affected: e.target.value === "" ? null : Number(e.target.value) })} />
          </label>
          <label className="field">Place
            <input maxLength={500} value={facts.location_description ?? ""} onChange={(e) => set({ location_description: e.target.value || null })} />
          </label>
        </div>
        <label className="field">Description
          <textarea rows={3} value={facts.description} onChange={(e) => set({ description: e.target.value })} />
        </label>
        {draft && draft.needs.length > 0 && (
          <p className="text-sm">Needs mentioned: {draft.needs.map((n) => label(n.resource_type)).join(", ")}</p>
        )}
        <Confirm title="Create incident" disabled={!facts.description.trim()}
          explain="A new incident is created as unverified, using the details above."
          onConfirm={review("create_incident", { incident: facts })} />
      </section>

      <section className="card space-y-2">
        <h2>Possible duplicates</h2>
        <p className="text-xs">Similarity does not prove two reports describe the same event.</p>
        {analysis.duplicate_incidents.length + analysis.duplicate_reports.length === 0 && <p className="text-sm">None found.</p>}
        {analysis.duplicate_incidents.map((match) => (
          <div key={match.candidate_id} className="space-y-1 rounded border border-slate-300 p-2">
            <p className="text-sm"><strong>Incident:</strong> {describe(match.candidate_id)?.description ?? match.candidate_id.slice(0, 8)}</p>
            <Candidate match={match} />
            <Confirm title="Link to this incident" explain="This report becomes a source of that incident."
              onConfirm={review("link_to_incident", { incident_id: match.candidate_id })} />
          </div>
        ))}
        {analysis.duplicate_reports.map((match) => (
          <div key={match.candidate_id} className="space-y-1">
            <ReportSource id={match.candidate_id} />
            <Candidate match={match} />
          </div>
        ))}
        <label className="field">Or link to another incident
          <select value={linkTo} onChange={(e) => setLinkTo(e.target.value)}>
            <option value="">Choose…</option>
            {incidents.data?.filter((i) => i.status !== "rejected").map((i) => (
              <option key={i.id} value={i.id}>{i.description.slice(0, 70)}</option>
            ))}
          </select>
        </label>
        {linkTo && <Confirm key={linkTo} title="Link to chosen incident" explain="This report becomes a source of that incident."
          onConfirm={review("link_to_incident", { incident_id: linkTo })} />}
      </section>

      <section className="flex flex-wrap gap-2" aria-label="Other actions">
        {report.status !== "clarification_requested" && (
          <Confirm title="Request clarification" explain="The report is held until more is known. The reporter is not notified automatically."
            onConfirm={review("request_clarification")} />
        )}
        <Confirm title="Reject report" explain="The report will not become an incident. You can reopen it later."
          onConfirm={review("reject")} />
      </section>
    </div>
  );
}

export function Verification() {
  const client = useQueryClient();
  const [params, setParams] = useSearchParams();
  const selected = params.get("report");
  const [view, setView] = useState<keyof typeof QUEUES>("open");
  const queue = useQuery({
    queryKey: ["reports", view],
    queryFn: async () => {
      const pages = await Promise.all(QUEUES[view].map((s) => api<Report[]>(`/reports?status=${s}&limit=200`)));
      return pages.flat().sort((a, b) => a.created_at.localeCompare(b.created_at));
    },
    refetchInterval: 15_000,
  });
  const report = useQuery({ queryKey: ["report", selected], queryFn: () => api<Report>(`/reports/${selected}`), enabled: !!selected });
  const analysis = useQuery({ queryKey: ["analysis", selected], queryFn: () => api<Analysis>(`/reports/${selected}/analysis`), enabled: !!selected });

  const done = async () => {
    setParams({});
    await client.invalidateQueries();
  };

  return (
    <div className="space-y-3">
      <h1>Verification Workspace</h1>
      <label className="field max-w-xs">Show
        <select value={view} onChange={(e) => { setView(e.target.value as keyof typeof QUEUES); setParams({}); }}>
          <option value="open">Awaiting review</option>
          <option value="rejected">Rejected</option>
        </select>
      </label>
      <ErrorNote error={queue.error ?? report.error ?? analysis.error} />
      <div className="grid gap-3 lg:grid-cols-[20rem_1fr_1fr]">
        <ul aria-label="Report queue" className="space-y-2">
          {queue.data?.length === 0 && <li className="text-sm">Nothing waiting. New reports appear once the worker has processed them.</li>}
          {queue.data?.map((r) => (
            <li key={r.id}>
              <button onClick={() => setParams({ report: r.id })} aria-pressed={r.id === selected}
                className={`card w-full cursor-pointer text-left ${r.id === selected ? "border-2 border-slate-900" : ""}`}>
                <Badge value={r.status} /> <span className="text-xs">{when(r.created_at)}</span>
                <span className="line-clamp-2 text-sm">{r.text}</span>
              </button>
            </li>
          ))}
        </ul>
        {selected ? (
          <>
            <section className="space-y-2">
              <h2>Original report</h2>
              <ReportSource id={selected} />
            </section>
            {report.data && analysis.data
              ? <Workspace key={selected} report={report.data} analysis={analysis.data} done={done} />
              : <p>Loading…</p>}
          </>
        ) : <p className="card text-sm">Select a report to review.</p>}
      </div>
    </div>
  );
}
