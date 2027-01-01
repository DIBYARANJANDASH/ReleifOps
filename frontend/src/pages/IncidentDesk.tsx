import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";

import { api } from "../api/client";
import { INCIDENT_TYPES, type Incident } from "../api/types";
import { MapView, type Pin } from "../components/Map";
import { BAND_LETTER, Badge, ErrorNote, label, Priority, when } from "../components/ui";
import { IncidentPanel } from "./IncidentDetail";

const PAGE = 200;
const BANDS = ["critical", "high", "medium", "low", "unassessed"];
const STATUSES = ["unverified", "verified", "disputed", "clarification_requested", "rejected"];

function Filter({ name, value, options, onChange }: {
  name: string; value: string; options: readonly string[]; onChange: (v: string) => void;
}) {
  return (
    <label className="field">{name}
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">All</option>
        {options.map((o) => <option key={o} value={o}>{label(o)}</option>)}
      </select>
    </label>
  );
}

export function IncidentDesk() {
  const [params, setParams] = useSearchParams();
  const selected = params.get("incident");
  const select = (id: string) => setParams({ incident: id }, { replace: true });
  const [status, setStatus] = useState("");
  const [type, setType] = useState("");
  const [band, setBand] = useState("");
  const incidents = useQuery({
    queryKey: ["incidents"],
    queryFn: () => api<Incident[]>(`/incidents?limit=${PAGE}`),
    refetchInterval: 15_000,
  });

  const bandOf = (i: Incident) => i.latest_risk?.band ?? "unassessed";
  // One filtered list feeds both the queue and the map, so they cannot disagree.
  // Highest priority first; unassessed sits with high, so it is not buried.
  const order = (i: Incident) => ({ critical: 0, high: 1, unassessed: 1, medium: 2, low: 3 })[bandOf(i)];
  const shown = (incidents.data ?? [])
    .filter((i) => (!status || i.status === status) && (!type || i.incident_type === type) && (!band || bandOf(i) === band))
    .sort((a, b) => order(a) - order(b) || b.created_at.localeCompare(a.created_at));
  const pins: Pin[] = shown.filter((i) => i.location).map((i) => ({
    id: i.id,
    point: i.location!,
    letter: BAND_LETTER[bandOf(i)],
    title: `${label(i.incident_type ?? "unknown")} incident: ${i.description.slice(0, 60)}`,
  }));
  const unmapped = shown.length - pins.length;

  return (
    <div className="space-y-3">
      <h1>Incident Desk</h1>
      <div className="grid max-w-2xl grid-cols-3 gap-2">
        <Filter name="Status" value={status} options={STATUSES} onChange={setStatus} />
        <Filter name="Type" value={type} options={INCIDENT_TYPES} onChange={setType} />
        <Filter name="Priority" value={band} options={BANDS} onChange={setBand} />
      </div>
      <ErrorNote error={incidents.error} />
      {incidents.data?.length === PAGE && <p role="alert" className="text-sm">Only the newest {PAGE} incidents are shown.</p>}
      <div className="grid gap-3 lg:grid-cols-[20rem_1fr_24rem]">
        <ul aria-label="Incident queue" className="max-h-[75vh] space-y-2 overflow-auto">
          {incidents.data && shown.length === 0 && <li className="text-sm">No incidents match.</li>}
          {shown.map((i) => (
            <li key={i.id}>
              <button onClick={() => select(i.id)} aria-pressed={i.id === selected}
                className={`card w-full cursor-pointer text-left ${i.id === selected ? "border-2 border-slate-900" : ""}`}>
                <span className="flex flex-wrap items-center gap-2">
                  <Badge value={i.status} /> <Priority band={bandOf(i)} />
                </span>
                <span className="block font-medium">{label(i.incident_type ?? "unknown type")}</span>
                <span className="line-clamp-2 text-sm">{i.description}</span>
                <span className="block text-xs">Logged {when(i.created_at)}{!i.location && " · not on map"}</span>
              </button>
            </li>
          ))}
        </ul>
        <div>
          <MapView className="h-[75vh]" pins={pins} selectedId={selected} onSelect={select} />
          {unmapped > 0 && <p className="text-sm">{unmapped} incident(s) have no coordinates and appear only in the list.</p>}
        </div>
        <div className="max-h-[75vh] overflow-auto">
          {selected ? <IncidentPanel id={selected} /> : <p className="card text-sm">Select an incident.</p>}
        </div>
      </div>
    </div>
  );
}
