import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { Incident, Proposal, Resource, RouteResult } from "../api/types";
import { can, useAuth } from "../auth";
import { Needs, Tasks } from "../components/Supply";
import { Badge, Confirm, ErrorNote, label, Priority, when } from "../components/ui";

const key = (needId: string, stockId: string) => `${needId}|${stockId}`;

function RouteInfo({ resourceId, incidentId }: { resourceId: string; incidentId: string }) {
  const [result, setResult] = useState<RouteResult | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const load = async () => {
    setError(null);
    try {
      setResult(await api<RouteResult>("/logistics/routes", {
        method: "POST", body: { resource_id: resourceId, incident_id: incidentId },
      }));
    } catch (e) {
      setError(e as Error);
    }
  };
  return (
    <span className="block text-xs">
      <button type="button" className="underline" onClick={load}>Route</button>
      <ErrorNote error={error} />
      {result && (
        <span className="block">
          {result.routes.map((r, i) => (
            <span key={i} className="block">
              {result.estimated ? "≈ " : ""}{(r.distance_m / 1000).toFixed(1)} km
              {r.duration_s !== null && `, ${Math.round(r.duration_s / 60)} min`}
            </span>
          ))}
          {result.provider}, {when(result.retrieved_at)}. {result.disclaimer}
        </span>
      )}
    </span>
  );
}

function Plan({ proposal }: { proposal: Proposal }) {
  const { me } = useAuth();
  const client = useQueryClient();
  const [edits, setEdits] = useState<Record<string, string>>({});
  const need = (id: string) => proposal.needs.find((n) => n.need_id === id)!;
  const stock = (id: string) => proposal.stock.find((s) => s.resource_id === id)!;
  const stale = proposal.changed_resource_ids.length > 0;
  const open = proposal.status === "proposed";
  const edited = Object.keys(edits).length > 0;

  const decide = (status: string) => async (reason: string) => {
    await api(`/allocations/${proposal.id}/decision`, { method: "POST", body: { status, reason } });
    await client.invalidateQueries();
  };
  const saveEdits = async (reason: string) => {
    const lines = proposal.plan.lines
      .map((l) => ({
        need_id: l.need_id, resource_id: l.stock_id,
        quantity: Number(edits[key(l.need_id, l.stock_id)] ?? l.quantity),
      }))
      .filter((l) => l.quantity > 0);
    await api(`/allocations/${proposal.id}/edit`, { method: "POST", body: { lines, reason } });
    setEdits({});
    await client.invalidateQueries();
  };

  return (
    <article className="card space-y-3" aria-label="Proposal">
      <div className="flex flex-wrap items-center gap-2">
        <h2>Proposal from {when(proposal.created_at)}</h2>
        <Badge value={proposal.status} />
        {proposal.plan.status !== "optimal" && <span className="text-xs">not proven optimal</span>}
      </div>
      {stale && <p role="alert" className="rounded border border-red-700 bg-red-50 p-2 text-sm">Inventory changed since this plan was made. It cannot be approved; generate a new one.</p>}
      {proposal.plan.warnings.map((w) => (
        <p key={w} role="alert" className="rounded border border-orange-700 bg-orange-50 p-2 text-sm">⚠ {w}</p>
      ))}
      <table className="w-full text-left text-sm">
        <thead>
          <tr><th>Incident</th><th>Resource</th><th>From</th><th>Distance</th><th>Quantity</th></tr>
        </thead>
        <tbody>
          {proposal.plan.lines.map((l) => (
            <tr key={key(l.need_id, l.stock_id)} className="border-t border-slate-200 align-top">
              <td>
                <Link to={`/incidents/${need(l.need_id).incident_id}`}>{need(l.need_id).incident_description.slice(0, 50)}</Link>
                <span className="block"><Priority band={need(l.need_id).priority} /> <Badge value={need(l.need_id).incident_status} /></span>
              </td>
              <td>{label(need(l.need_id).resource_type)}</td>
              <td>{stock(l.stock_id).depot_name}</td>
              <td>
                {l.distance_m === null ? "Unknown" : `≈ ${(l.distance_m / 1000).toFixed(1)} km`}
                <RouteInfo resourceId={l.stock_id} incidentId={need(l.need_id).incident_id} />
              </td>
              <td>
                {open && can.plan(me.user.roles) ? (
                  <input className="w-24" type="number" min={0} aria-label={`Quantity from ${stock(l.stock_id).depot_name} for ${label(need(l.need_id).resource_type)}`}
                    value={edits[key(l.need_id, l.stock_id)] ?? l.quantity}
                    onChange={(e) => setEdits({ ...edits, [key(l.need_id, l.stock_id)]: e.target.value })} />
                ) : l.quantity}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {proposal.plan.lines.length === 0 && <p className="text-sm">Nothing could be allocated.</p>}
      <div>
        <h2>Unmet demand</h2>
        {proposal.plan.unmet.length === 0 ? <p className="text-sm">None.</p> : (
          <ul className="text-sm">
            {proposal.plan.unmet.map((u) => (
              <li key={u.need_id}>{u.quantity} × {label(need(u.need_id).resource_type)} for {need(u.need_id).incident_description.slice(0, 50)}</li>
            ))}
          </ul>
        )}
      </div>
      <details className="text-sm">
        <summary>Optimization assumptions</summary>
        <ul className="list-disc pl-5">{proposal.plan.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
      </details>
      {open && (
        <div className="flex flex-wrap gap-2">
          {edited && can.plan(me.user.roles) && (
            <Confirm title="Save edited plan" explain="Creates a new proposal with your quantities. It still needs approval." onConfirm={saveEdits} />
          )}
          {can.approveAllocation(me.user.roles) ? (
            <>
              <Confirm title="Approve plan" disabled={stale || edited || proposal.plan.lines.length === 0}
                explain="Takes these quantities from inventory and creates tasks. Nothing is dispatched automatically." onConfirm={decide("approved")} />
              <Confirm title="Reject plan" explain="No inventory is changed." onConfirm={decide("rejected")} />
            </>
          ) : <p className="text-sm">A resource manager approves or rejects this plan.</p>}
        </div>
      )}
    </article>
  );
}

function Planner({ onCreated }: { onCreated: (id: string) => void }) {
  const client = useQueryClient();
  const [unverified, setUnverified] = useState(false);
  const [capacity, setCapacity] = useState<Record<string, string>>({});
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);
  const resources = useQuery({ queryKey: ["resources"], queryFn: () => api<Resource[]>("/resources") });
  const depots = [...new Map((resources.data ?? []).map((r) => [r.depot_id, r.depot_name]))];

  const generate = async () => {
    setBusy(true);
    setError(null);
    try {
      const depot_capacity = Object.fromEntries(
        Object.entries(capacity).filter(([, v]) => v !== "").map(([k, v]) => [k, Number(v)]));
      const proposal = await api<Proposal>("/allocations/proposals", {
        method: "POST", body: { include_unverified: unverified, depot_capacity },
      });
      await client.invalidateQueries({ queryKey: ["proposals"] });
      onCreated(proposal.id);
    } catch (e) {
      setError(e as Error);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card space-y-2">
      <h2>Generate a plan</h2>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" className="w-auto" checked={unverified} onChange={(e) => setUnverified(e.target.checked)} />
        Include incidents that are not verified
      </label>
      <details className="text-sm">
        <summary>Transport limits per depot (optional)</summary>
        {depots.map(([id, name]) => (
          <label key={id} className="field">{name}: total load it can move
            <input type="number" min={0} value={capacity[id] ?? ""} placeholder="No limit"
              onChange={(e) => setCapacity({ ...capacity, [id]: e.target.value })} />
          </label>
        ))}
      </details>
      <ErrorNote error={error} />
      <button className="btn btn-primary" disabled={busy} onClick={generate}>{busy ? "Working…" : "Generate plan"}</button>
    </div>
  );
}

export function Allocation() {
  const { me } = useAuth();
  const [selected, setSelected] = useState<string | null>(null);
  const [incidentId, setIncidentId] = useState("");
  const incidents = useQuery({ queryKey: ["incidents"], queryFn: () => api<Incident[]>("/incidents?limit=200") });
  const proposals = useQuery({ queryKey: ["proposals"], queryFn: () => api<Proposal[]>("/allocations"), refetchInterval: 15_000 });
  const current = proposals.data?.find((p) => p.id === selected) ?? proposals.data?.[0];

  return (
    <div className="space-y-3">
      <h1>Allocation Planning</h1>
      <ErrorNote error={incidents.error ?? proposals.error} />
      <div className="grid gap-3 lg:grid-cols-[22rem_1fr]">
        <div className="space-y-3">
          <div className="card space-y-2">
            <h2>Incident requirements</h2>
            <label className="field">Incident
              <select value={incidentId} onChange={(e) => setIncidentId(e.target.value)}>
                <option value="">Choose…</option>
                {incidents.data?.filter((i) => i.status !== "rejected").map((i) => (
                  <option key={i.id} value={i.id}>{label(i.status)}: {i.description.slice(0, 60)}</option>
                ))}
              </select>
            </label>
            {incidentId && <Needs key={incidentId} incidentId={incidentId} />}
          </div>
          {can.plan(me.user.roles) && <Planner onCreated={setSelected} />}
          <div className="card">
            <h2>Proposals</h2>
            {proposals.data?.length === 0 && <p className="text-sm">None yet.</p>}
            <ul className="space-y-1">
              {proposals.data?.map((p) => (
                <li key={p.id}>
                  <button className="btn w-full text-left" aria-pressed={p.id === current?.id} onClick={() => setSelected(p.id)}>
                    {when(p.created_at)} · {label(p.status)}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </div>
        <div className="space-y-3">
          {current ? <Plan key={current.id} proposal={current} /> : <p className="card text-sm">No proposal selected.</p>}
          <div className="card"><Tasks /></div>
        </div>
      </div>
    </div>
  );
}
