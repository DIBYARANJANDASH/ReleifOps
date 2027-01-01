import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { api } from "../api/client";
import { RESOURCE_TYPES, type Need, type Task } from "../api/types";
import { can, useAuth } from "../auth";
import { Badge, Confirm, ErrorNote, label } from "./ui";

export function Needs({ incidentId }: { incidentId: string }) {
  const { me } = useAuth();
  const client = useQueryClient();
  const needs = useQuery({ queryKey: ["needs", incidentId], queryFn: () => api<Need[]>(`/incidents/${incidentId}/needs`) });
  const [type, setType] = useState<string>("food");
  const [quantity, setQuantity] = useState("");
  const [basis, setBasis] = useState("estimated");
  const [error, setError] = useState<Error | null>(null);
  const mayPlan = can.plan(me.user.roles);

  const add = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    try {
      await api(`/incidents/${incidentId}/needs`, {
        method: "POST", body: { resource_type: type, quantity: Number(quantity), provenance: basis },
      });
      setQuantity("");
      await client.invalidateQueries({ queryKey: ["needs", incidentId] });
    } catch (e) {
      setError(e as Error);
    }
  };

  return (
    <section className="space-y-2">
      <h2>Resource needs</h2>
      <ErrorNote error={needs.error} />
      {needs.data?.length === 0 && <p className="text-sm">None recorded.</p>}
      <ul className="space-y-1 text-sm">
        {needs.data?.map((n) => (
          <li key={n.id} className="flex flex-wrap items-center gap-2">
            <span>{label(n.resource_type)}: {n.quantity} ({n.allocated} allocated)</span>
            <Badge value={n.provenance} />
          </li>
        ))}
      </ul>
      {mayPlan && (
        <form onSubmit={add} aria-label="Add need" className="grid grid-cols-3 gap-2">
          <label className="field">Resource
            <select value={type} onChange={(e) => setType(e.target.value)}>
              {RESOURCE_TYPES.map((t) => <option key={t} value={t}>{label(t)}</option>)}
            </select>
          </label>
          <label className="field">Quantity needed
            <input type="number" min={1} required value={quantity} onChange={(e) => setQuantity(e.target.value)} />
          </label>
          <label className="field">How known
            <select value={basis} onChange={(e) => setBasis(e.target.value)}>
              {["estimated", "reported", "verified"].map((b) => <option key={b} value={b}>{label(b)}</option>)}
            </select>
          </label>
          <button className="btn col-span-3">Add need</button>
        </form>
      )}
      <ErrorNote error={error} />
    </section>
  );
}

export function Tasks({ incidentId }: { incidentId?: string }) {
  const { me } = useAuth();
  const client = useQueryClient();
  const tasks = useQuery({
    queryKey: ["tasks", incidentId ?? "all"],
    queryFn: () => api<Task[]>(`/tasks${incidentId ? `?incident_id=${incidentId}` : ""}`),
  });
  const mayClose = can.approveAllocation(me.user.roles);
  const close = (id: string, status: string) => async (reason: string) => {
    await api(`/tasks/${id}/status`, { method: "POST", body: { status, reason } });
    await client.invalidateQueries();
  };

  return (
    <section className="space-y-2">
      <h2>{incidentId ? "Related tasks" : "Tasks"}</h2>
      <p className="text-xs">A work list from approved plans. Nothing is dispatched by this system.</p>
      <ErrorNote error={tasks.error} />
      {tasks.data?.length === 0 && <p className="text-sm">No tasks.</p>}
      <ul className="space-y-2 text-sm">
        {tasks.data?.map((t) => (
          <li key={t.id} className="flex flex-wrap items-center gap-2">
            <span>{t.quantity} × {label(t.resource_type)} from {t.depot_name}: {label(t.status)}</span>
            {t.incident_status === "rejected" && <strong role="alert">Incident was rejected.</strong>}
            {mayClose && t.status === "open" && (
              <>
                <Confirm title="Mark done" explain="Records that these goods were delivered." onConfirm={close(t.id, "done")} />
                <Confirm title="Cancel task" explain="The quantity returns to inventory." onConfirm={close(t.id, "cancelled")} />
              </>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
