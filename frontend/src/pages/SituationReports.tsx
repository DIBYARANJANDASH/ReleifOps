import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { ReportSection, Situation, SourceRef } from "../api/types";
import { can, useAuth } from "../auth";
import { Badge, Confirm, ErrorNote, label, when } from "../components/ui";

const SECTIONS: [ReportSection, string][] = [
  ["overview", "Overview (machine-written)"],
  ["verified_incidents", "Verified incidents"],
  ["unverified_reports", "NOT VERIFIED: incidents and reports"],
  ["geographic_distribution", "Geographic distribution"],
  ["resource_availability", "Resource availability"],
  ["resource_shortages", "Resource shortages"],
  ["recent_changes", "Changes in the last 24 hours"],
  ["unresolved_issues", "Unresolved issues"],
];

function Source({ source, reviewer }: { source: SourceRef; reviewer: boolean }) {
  const name = `${label(source.source_type)} ${source.source_id.slice(0, 8)}`;
  if (source.source_type === "incident") return <Link to={`/incidents/${source.source_id}`}>{name}</Link>;
  if (source.source_type === "report" && reviewer) {
    return <Link to={`/verification?report=${source.source_id}`}>{name}</Link>;
  }
  return <span title={source.source_id}>{name}</span>;
}

function Document({ report }: { report: Situation }) {
  const { me } = useAuth();
  const client = useQueryClient();
  const reviewer = can.review(me.user.roles);
  const outdated = report.outdated_incident_ids.length > 0;
  const decide = (status: string) => async (reason: string) => {
    await api(`/situation-reports/${report.id}/decision`, { method: "POST", body: { status, reason } });
    await client.invalidateQueries({ queryKey: ["situations"] });
  };

  return (
    <article className="card space-y-4" aria-label="Situation report">
      <div className="flex flex-wrap items-center gap-2">
        <h2>Data as of {when(report.draft.generated_at)}</h2>
        <Badge value={report.status} />
        {report.status !== "approved" && <strong className="text-sm">Not an official report</strong>}
      </div>
      {outdated && <p role="alert" className="rounded border border-red-700 bg-red-50 p-2 text-sm">Incidents changed since this draft. It cannot be approved; generate a new one.</p>}
      {report.draft.notes.map((n) => <p key={n} className="text-sm">{n}</p>)}
      {SECTIONS.map(([name, title]) => {
        const claims = report.draft[name];
        if (name === "overview" && claims.length === 0) return null;
        return (
          <section key={name} className={name === "unverified_reports" ? "border-l-4 border-amber-700 pl-3" : ""}>
            <h2>{title}</h2>
            {claims.length === 0 && <p className="text-sm">Nothing recorded.</p>}
            <ul className="space-y-1 text-sm">
              {claims.map((claim, i) => (
                <li key={i}>
                  {claim.text}
                  <details className="text-xs">
                    <summary>{claim.sources.length} source(s)</summary>
                    <ul>
                      {claim.sources.map((s) => (
                        <li key={s.source_type + s.source_id} className="flex gap-2">
                          <Source source={s} reviewer={reviewer} /> <Badge value={s.provenance} />
                        </li>
                      ))}
                    </ul>
                  </details>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
      <div className="flex flex-wrap gap-2">
        {report.status === "draft" && reviewer && (
          <>
            <Confirm title="Approve report" disabled={outdated}
              explain="It becomes an official report that can be exported. Check every section first." onConfirm={decide("approved")} />
            <Confirm title="Reject report" explain="The draft is kept but cannot be exported." onConfirm={decide("rejected")} />
          </>
        )}
        {report.status === "approved" && (
          <a className="btn" href={`/api/v1/situation-reports/${report.id}/export`} download>Export (Markdown)</a>
        )}
      </div>
    </article>
  );
}

export function SituationReports() {
  const { me } = useAuth();
  const client = useQueryClient();
  const [selected, setSelected] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const reports = useQuery({ queryKey: ["situations"], queryFn: () => api<Situation[]>("/situation-reports"), refetchInterval: 30_000 });
  const current = reports.data?.find((r) => r.id === selected) ?? reports.data?.[0];

  const generate = async () => {
    setBusy(true);
    setError(null);
    try {
      const created = await api<Situation>("/situation-reports/drafts", { method: "POST" });
      await client.invalidateQueries({ queryKey: ["situations"] });
      setSelected(created.id);
    } catch (e) {
      setError(e as Error);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-3">
      <h1>Situation Reports</h1>
      <ErrorNote error={error ?? reports.error} />
      <div className="grid gap-3 lg:grid-cols-[16rem_1fr]">
        <div className="space-y-2">
          {can.review(me.user.roles) && (
            <button className="btn btn-primary w-full" disabled={busy} onClick={generate}>
              {busy ? "Drafting…" : "Generate draft"}
            </button>
          )}
          <ul className="space-y-1">
            {reports.data?.map((r) => (
              <li key={r.id}>
                <button className="btn w-full text-left" aria-pressed={r.id === current?.id} onClick={() => setSelected(r.id)}>
                  {when(r.draft.generated_at)} · {label(r.status)}
                </button>
              </li>
            ))}
          </ul>
        </div>
        {current ? <Document key={current.id} report={current} /> : <p className="card text-sm">No reports yet.</p>}
      </div>
    </div>
  );
}
