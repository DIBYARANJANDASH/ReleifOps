import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { Incident, Overview as Data } from "../api/types";
import { can, useAuth } from "../auth";
import { MapView } from "../components/Map";
import { BAND_LETTER, Badge, ErrorNote, label, Priority, when } from "../components/ui";

function Count({ name, value }: { name: string; value: number }) {
  return (
    <div className="card">
      <p className="text-xs text-slate-600">{name}</p>
      <p className="text-2xl font-semibold">{value}</p>
    </div>
  );
}

export function Overview() {
  const { me } = useAuth();
  const navigate = useNavigate();
  const overview = useQuery({ queryKey: ["overview"], queryFn: () => api<Data>("/overview"), refetchInterval: 15_000 });
  const incidents = useQuery({ queryKey: ["incidents"], queryFn: () => api<Incident[]>("/incidents?limit=200"), refetchInterval: 15_000 });
  const data = overview.data;
  if (!data) return <><ErrorNote error={overview.error} /><p>Loading…</p></>;
  const total = Object.values(data.incidents_by_status).reduce((a, b) => a + b, 0);
  const pins = (incidents.data ?? []).filter((i) => i.location && i.status !== "rejected").map((i) => ({
    id: i.id, point: i.location!, letter: BAND_LETTER[i.latest_risk?.band ?? "unassessed"],
    title: i.description.slice(0, 60),
  }));

  return (
    <div className="space-y-3">
      <h1>Overview</h1>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Count name="Incidents" value={total} />
        <Count name="Verified" value={data.incidents_by_status.verified ?? 0} />
        <Count name="Unverified" value={data.incidents_by_status.unverified ?? 0} />
        <Count name="Reports awaiting review" value={data.reports_awaiting_review} />
        <Count name="Reports being processed" value={data.reports_processing} />
      </div>
      {data.reports_awaiting_review > 0 && can.review(me.user.roles) && <Link to="/verification">Go to the review queue</Link>}
      <div className="grid gap-3 lg:grid-cols-2">
        <section className="card space-y-2">
          <h2>Priority incidents</h2>
          {data.priority_incidents.length === 0 && <p className="text-sm">None high, critical or unassessed.</p>}
          <ul className="space-y-2 text-sm">
            {data.priority_incidents.map((i) => (
              <li key={i.id}>
                <span className="flex flex-wrap gap-2"><Priority band={i.band} /> <Badge value={i.status} /></span>
                <Link to={`/incidents/${i.id}`}>{i.description.slice(0, 80)}</Link>
              </li>
            ))}
          </ul>
        </section>
        <MapView className="h-80" pins={pins} onSelect={(id) => navigate(`/incidents/${id}`)} />
        <section className="card space-y-1">
          <h2>Resource shortages (verified incidents)</h2>
          {data.shortages.length === 0 && <p className="text-sm">No shortage against recorded needs.</p>}
          <ul className="text-sm">
            {data.shortages.map((s) => (
              <li key={s.resource_type}>{label(s.resource_type)}: {s.needed} needed, {s.available} available</li>
            ))}
          </ul>
        </section>
        <section className="card space-y-1">
          <h2>Recent activity</h2>
          <ul className="text-sm">
            {data.recent_activity.map((a) => (
              <li key={a.id}>{when(a.occurred_at)}: {label(a.action.replace(".", " "))}</li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
