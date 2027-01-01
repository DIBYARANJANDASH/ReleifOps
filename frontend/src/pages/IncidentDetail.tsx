import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";

import { api } from "../api/client";
import type { IncidentDetail, IncidentStatus, Report } from "../api/types";
import { can, useAuth } from "../auth";
import { MapView } from "../components/Map";
import { Needs, Tasks } from "../components/Supply";
import { BAND_LETTER, Badge, Confirm, ErrorNote, Fact, label, Priority, when } from "../components/ui";

// Mirrors domain/state_machines.py; the server has the final say.
const NEXT: Record<IncidentStatus, IncidentStatus[]> = {
  unverified: ["verified", "disputed", "rejected", "clarification_requested"],
  clarification_requested: ["verified", "disputed", "rejected"],
  verified: ["disputed", "rejected"],
  disputed: ["verified", "rejected", "clarification_requested"],
  rejected: ["unverified"],
};
const VERB: Record<IncidentStatus, string> = {
  verified: "Verify", disputed: "Mark disputed", rejected: "Reject incident",
  clarification_requested: "Request clarification", unverified: "Reopen",
};

export function ReportSource({ id }: { id: string }) {
  const report = useQuery({ queryKey: ["report", id], queryFn: () => api<Report>(`/reports/${id}`) });
  if (report.error) return <p className="text-sm">Source report not available to you.</p>;
  if (!report.data) return <p className="text-sm">Loading source…</p>;
  const r = report.data;
  return (
    <article className="rounded border border-slate-300 p-2 text-sm">
      <div className="flex flex-wrap gap-2 text-xs">
        <Badge value="reported" /> <span>Received {when(r.created_at)}</span> <span>Source {r.id.slice(0, 8)}</span>
      </div>
      <p className="whitespace-pre-wrap">{r.text}</p>
      {r.location_description && <p className="text-xs">Place given: {r.location_description}</p>}
      {r.evidence.length > 0 && (
        <ul className="text-xs">
          {r.evidence.map((e, i) => (
            <li key={e.id}><a href={`/api/v1/evidence/${e.id}`} download>Evidence {i + 1} ({e.content_type})</a></li>
          ))}
        </ul>
      )}
    </article>
  );
}

export function IncidentPanel({ id, full = false }: { id: string; full?: boolean }) {
  const { me } = useAuth();
  const client = useQueryClient();
  const incident = useQuery({ queryKey: ["incident", id], queryFn: () => api<IncidentDetail>(`/incidents/${id}`) });
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ["incident", id] }),
      client.invalidateQueries({ queryKey: ["incidents"] }),
    ]);

  if (incident.error) return <ErrorNote error={incident.error} />;
  const data = incident.data;
  if (!data) return <p>Loading…</p>;
  const risk = data.latest_risk;
  const mayDecide = can.review(me.user.roles);

  return (
    <div className="card space-y-4">
      <div className="space-y-1">
        <h2>{data.incident_type ? label(data.incident_type) : "Incident of unknown type"}</h2>
        <div className="flex flex-wrap items-center gap-2">
          <Badge value={data.status} />
          <Priority band={risk?.band ?? "unassessed"} />
        </div>
        <p className="whitespace-pre-wrap text-sm">{data.description}</p>
        {!full && <Link to={`/incidents/${data.id}`}>Open full detail</Link>}
      </div>
      <dl className="grid grid-cols-2 gap-2 text-sm">
        <Fact name="People affected">{data.people_affected}</Fact>
        <Fact name="Urgency">{data.urgency && label(data.urgency)}</Fact>
        <Fact name="Damage">{data.damage && label(data.damage)}</Fact>
        <Fact name="Access">{data.access && label(data.access)}</Fact>
        <Fact name="Observed">{data.observed_at && when(data.observed_at)}</Fact>
        <Fact name="Place">
          {data.location_description ??
            (data.location && `${data.location.latitude.toFixed(5)}, ${data.location.longitude.toFixed(5)}`)}
        </Fact>
      </dl>
      {full && data.location && (
        <MapView className="h-64" selectedId={data.id}
          pins={[{ id: data.id, point: data.location, letter: BAND_LETTER[risk?.band ?? "unassessed"], title: "Incident location" }]} />
      )}

      <section className="space-y-1">
        <h2>Risk factors</h2>
        {risk ? (
          <>
            <p className="text-sm">Score {risk.score}, ruleset {risk.ruleset_version} (placeholder weights).</p>
            <ul className="text-sm">
              {risk.contributions.map((c) => <li key={c.factor}>{label(c.factor)}: {label(c.value)} (+{c.points})</li>)}
            </ul>
            {risk.missing_information.length > 0 && (
              <p className="text-sm">Not known: {risk.missing_information.map(label).join(", ")}</p>
            )}
          </>
        ) : <p className="text-sm">Not assessed yet.</p>}
        {mayDecide && (
          <button className="btn" onClick={async () => { await api(`/incidents/${id}/risk-assessments`, { method: "POST" }); await refresh(); }}>
            {risk ? "Recalculate priority" : "Calculate priority"}
          </button>
        )}
      </section>

      {mayDecide && (
        <section className="flex flex-wrap gap-2" aria-label="Verification actions">
          {NEXT[data.status].map((status) => (
            <Confirm key={`${id}-${status}`} title={VERB[status]}
              explain={`This changes the incident from ${label(data.status)} to ${label(status)}.`}
              onConfirm={async (reason) => {
                await api(`/incidents/${id}/verification`, { method: "POST", body: { status, reason } });
                await refresh();
              }} />
          ))}
        </section>
      )}

      <Needs incidentId={id} />
      <Tasks incidentId={id} />

      <section className="space-y-2">
        <h2>Source reports ({data.report_ids.length})</h2>
        {data.report_ids.map((reportId) => <ReportSource key={reportId} id={reportId} />)}
      </section>

      <section>
        <h2>Verification history</h2>
        {data.verification_history.length === 0 && <p className="text-sm">No decision yet.</p>}
        <ol className="space-y-1 text-sm">
          {data.verification_history.map((e) => (
            <li key={e.created_at}>
              {when(e.created_at)}: {label(e.previous_status)} → {label(e.new_status)} by{" "}
              {e.actor_id === me.user.id ? "you" : `user ${e.actor_id.slice(0, 8)}`}. “{e.reason}”
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}

export function IncidentPage() {
  const { id = "" } = useParams();
  return (
    <div className="mx-auto max-w-3xl space-y-2">
      <Link to={`/incidents?incident=${id}`}>← Back to Incident Desk</Link>
      <IncidentPanel id={id} full />
    </div>
  );
}
