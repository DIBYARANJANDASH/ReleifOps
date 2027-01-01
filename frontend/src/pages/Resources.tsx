import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { api } from "../api/client";
import { RESOURCE_TYPES, type AuditEntry, type GeoPoint, type Resource } from "../api/types";
import { can, useAuth } from "../auth";
import { MapView } from "../components/Map";
import { Confirm, ErrorNote, label, when } from "../components/ui";

function History({ id }: { id: string }) {
  const history = useQuery({ queryKey: ["history", id], queryFn: () => api<AuditEntry[]>(`/resources/${id}/history`) });
  return (
    <ol className="text-xs">
      {history.data?.map((e) => (
        <li key={e.id}>{when(e.occurred_at)}: {e.new_state} — “{e.reason}”</li>
      ))}
    </ol>
  );
}

function Row({ row, editable }: { row: Resource; editable: boolean }) {
  const client = useQueryClient();
  const [available, setAvailable] = useState(String(row.available));
  const [open, setOpen] = useState(false);
  return (
    <li className="card space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <h2>{label(row.resource_type)} at {row.depot_name}</h2>
        <strong>{row.available} available</strong>
        <span className="text-xs">updated {when(row.updated_at)}</span>
        {row.stale && <strong role="alert" className="text-xs">⚠ Not confirmed for over 24 hours</strong>}
        {!row.location && <span className="text-xs">No location</span>}
      </div>
      {editable && (
        <div className="flex flex-wrap items-end gap-2">
          <label className="field w-40">New quantity
            <input type="number" min={0} value={available} onChange={(e) => setAvailable(e.target.value)} />
          </label>
          <Confirm title="Update stock" disabled={available === ""}
            explain={`Sets the quantity to ${available}. Saving the same number confirms it is current.`}
            onConfirm={async (reason) => {
              await api(`/resources/${row.id}`, { method: "PATCH", body: { version: row.version, available: Number(available), reason } });
              await client.invalidateQueries();
            }} />
        </div>
      )}
      <button className="btn" aria-expanded={open} onClick={() => setOpen(!open)}>History</button>
      {open && <History id={row.id} />}
    </li>
  );
}

function AddResource() {
  const client = useQueryClient();
  const [depot, setDepot] = useState("");
  const [type, setType] = useState<string>("food");
  const [quantity, setQuantity] = useState("");
  const [load, setLoad] = useState("0");
  const [point, setPoint] = useState<GeoPoint | null>(null);
  const [showMap, setShowMap] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    try {
      await api("/resources", {
        method: "POST",
        body: { depot_name: depot, resource_type: type, available: Number(quantity), load_per_unit: Number(load), location: point },
      });
      setQuantity("");
      await client.invalidateQueries({ queryKey: ["resources"] });
    } catch (e) {
      setError(e as Error);
    }
  };

  return (
    <form onSubmit={submit} aria-label="Add resource" className="card space-y-2">
      <h2>Add to inventory</h2>
      <label className="field">Depot
        <input required maxLength={200} value={depot} onChange={(e) => setDepot(e.target.value)} />
      </label>
      <label className="field">Resource
        <select value={type} onChange={(e) => setType(e.target.value)}>
          {RESOURCE_TYPES.map((t) => <option key={t} value={t}>{label(t)}</option>)}
        </select>
      </label>
      <label className="field">Quantity available
        <input type="number" min={0} required value={quantity} onChange={(e) => setQuantity(e.target.value)} />
      </label>
      <label className="field">Transport load per unit (0 if it does not matter)
        <input type="number" min={0} value={load} onChange={(e) => setLoad(e.target.value)} />
      </label>
      <button type="button" className="btn" onClick={() => setShowMap(!showMap)}>{showMap ? "Hide map" : "Set location on map"}</button>
      {point && <span className="ml-2 text-sm">{point.latitude.toFixed(4)}, {point.longitude.toFixed(4)}</span>}
      {showMap && (
        <MapView className="h-64" onPick={setPoint} pins={point ? [{ id: "new", point, letter: "D", title: "Depot" }] : []} />
      )}
      <ErrorNote error={error} />
      <button className="btn btn-primary">Add</button>
    </form>
  );
}

export function Resources() {
  const { me } = useAuth();
  const editable = can.editInventory(me.user.roles);
  const resources = useQuery({ queryKey: ["resources"], queryFn: () => api<Resource[]>("/resources"), refetchInterval: 30_000 });
  return (
    <div className="mx-auto max-w-5xl space-y-3">
      <h1>Resource Center</h1>
      <ErrorNote error={resources.error} />
      <div className={editable ? "grid gap-3 lg:grid-cols-[1fr_20rem]" : ""}>
        <ul aria-label="Inventory" className="space-y-2">
          {resources.data?.length === 0 && <li className="text-sm">No inventory recorded.</li>}
          {resources.data?.map((r) => <Row key={`${r.id}-${r.version}`} row={r} editable={editable} />)}
        </ul>
        {editable && <AddResource />}
      </div>
    </div>
  );
}
