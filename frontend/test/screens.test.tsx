import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { api } from "../src/api/client";
import type { Incident, Report } from "../src/api/types";
import type { Pin } from "../src/components/Map";
import { IncidentDesk } from "../src/pages/IncidentDesk";
import { Login } from "../src/pages/Login";
import { Reports } from "../src/pages/Reports";
import { Verification } from "../src/pages/Verification";
import { server, show } from "./helpers";

// Leaflet needs a real browser; this stand-in exposes what the map was given.
vi.mock("../src/components/Map", () => ({
  MapView: ({ pins, selectedId, onSelect }: { pins: Pin[]; selectedId?: string; onSelect?: (id: string) => void }) => (
    <div aria-label="Map">
      {pins.map((p) => (
        <button key={p.id} aria-current={p.id === selectedId} onClick={() => onSelect?.(p.id)}>pin {p.title}</button>
      ))}
    </div>
  ),
}));
vi.mock("../src/auth", () => ({
  can: { review: () => true, viewIncidents: () => true },
  useAuth: () => ({ me: { user: { id: "me", roles: ["coordinator"] } } }),
}));

const incident = (id: string, extra: Partial<Incident>): Incident => ({
  id, status: "unverified", created_at: "2026-12-31T10:00:00Z", latest_risk: null,
  incident_type: "flood", description: `incident ${id}`, location: { latitude: 20, longitude: 85 },
  location_description: null, observed_at: null, people_affected: null, urgency: null,
  damage: null, access: null, ...extra,
});

const report: Report = {
  id: "r1", reporter_id: "u1", status: "needs_review", text: "Water near the bridge",
  location: null, location_description: null, observed_at: null,
  created_at: "2026-12-31T10:00:00Z", evidence: [],
};

describe("API client", () => {
  it("sends the CSRF token only on changes", async () => {
    document.cookie = "reliefops_csrf=tok123";
    const calls = server(() => [200, {}]);
    await api("/reports");
    await api("/auth/logout", { method: "POST" });
    expect(calls[0].headers["X-CSRF-Token"]).toBeUndefined();
    expect(calls[1].headers["X-CSRF-Token"]).toBe("tok123");
  });
});

describe("Login", () => {
  it("asks which organization when there are several", async () => {
    const calls = server((c) =>
      c.body.organization_id
        ? [200, { organization_name: "Beta" }]
        : [409, { error: { message: "Choose an organization.", organizations: [{ id: "a", name: "Alpha" }, { id: "b", name: "Beta" }] } }]);
    const done = vi.fn();
    show(<Login onSignedIn={done} />);
    await userEvent.type(screen.getByLabelText("Email"), "a@b.org");
    await userEvent.type(screen.getByLabelText("Password"), "secret-password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await userEvent.selectOptions(await screen.findByLabelText("Organization"), "b");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(done).toHaveBeenCalled());
    expect(calls[1].body.organization_id).toBe("b");
  });
});

describe("Report form", () => {
  it("reuses the idempotency key on retry and changes it when the content changes", async () => {
    const calls = server((c) => (c.method === "GET" ? [200, []] : [500, { error: { message: "Server trouble." } }]));
    show(<Reports />);
    const box = screen.getByLabelText("What is happening?");
    const send = () => userEvent.click(screen.getByRole("button", { name: "Send report" }));
    await userEvent.type(box, "Flood");
    await send();
    await screen.findByText("Server trouble.");
    await send();
    await userEvent.type(box, " rising");
    await send();
    const keys = calls.filter((c) => c.method === "POST").map((c) => c.headers["Idempotency-Key"]);
    expect(keys).toHaveLength(3);
    expect(keys[0]).toBe(keys[1]);
    expect(keys[2]).not.toBe(keys[1]);
    expect(box).toHaveValue("Flood rising");
  });
});

describe("Incident Desk", () => {
  const rows = [incident("a", { status: "verified" }), incident("b", { incident_type: "fire" }), incident("c", { location: null })];
  const route = (c: { path: string }): [number, unknown] =>
    c.path.startsWith("/incidents?")
      ? [200, rows]
      : [200, { ...rows[0], report_ids: [], verification_history: [] }];

  it("keeps the list and the map in step when filtering", async () => {
    server(route);
    show(<IncidentDesk />);
    const queue = screen.getByRole("list", { name: "Incident queue" });
    const map = screen.getByLabelText("Map");
    await waitFor(() => expect(within(queue).getAllByRole("listitem")).toHaveLength(3));
    expect(within(map).getAllByRole("button")).toHaveLength(2);
    expect(screen.getByText(/1 incident\(s\) have no coordinates/)).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Type"), "fire");
    expect(within(queue).getAllByRole("listitem")).toHaveLength(1);
    expect(within(map).getAllByRole("button")).toHaveLength(1);
  });

  it("selects the same incident from map and list", async () => {
    server(route);
    show(<IncidentDesk />);
    const pin = await screen.findByRole("button", { name: /pin Flood incident: incident a/ });
    await userEvent.click(pin);
    expect(pin).toHaveAttribute("aria-current", "true");
    const queue = screen.getByRole("list", { name: "Incident queue" });
    expect(within(queue).getByRole("button", { name: /incident a/ })).toHaveAttribute("aria-pressed", "true");
    expect(await screen.findByRole("heading", { name: "Risk factors" })).toBeInTheDocument();
  });
});

describe("Verification Workspace", () => {
  const route = (c: { path: string; method: string }): [number, unknown] => {
    if (c.method === "POST") return [200, { report_status: "linked", incident_id: "i1" }];
    if (c.path.startsWith("/reports?status=needs_review")) return [200, [report]];
    if (c.path.startsWith("/reports?")) return [200, []];
    if (c.path === "/reports/r1") return [200, report];
    if (c.path === "/reports/r1/analysis") {
      return [200, {
        report_id: "r1", outcome: "drafted", provider: "fake:keywords", analysed_at: "2026-12-31T10:01:00Z",
        draft: {
          incident_type: "flood", description: "Water near the bridge", people_affected: null,
          urgency: null, damage: null, access: null, location_description: null, needs: [],
          quality_flags: ["possible_prompt_injection"],
        },
        missing_information: ["people_affected"], unanalysed_evidence_ids: [],
        duplicate_incidents: [], duplicate_reports: [],
      }];
    }
    return [200, []];
  };

  it("labels provenance, warns, and needs a reason before creating an incident", async () => {
    const calls = server(route);
    show(<Verification />, "/verification?report=r1");
    expect(await screen.findByRole("heading", { name: "Extracted details" })).toBeInTheDocument();
    expect(screen.getByText(/Warning: Possible prompt injection/)).toBeInTheDocument();
    expect(await screen.findByText("Reported")).toBeInTheDocument();
    expect(screen.getByText("Extracted")).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText("People affected"), "7");
    await userEvent.click(screen.getByRole("button", { name: "Create incident" }));
    const confirm = screen.getByRole("button", { name: "Confirm" });
    expect(confirm).toBeDisabled();
    expect(calls.some((c) => c.method === "POST")).toBe(false);
    await userEvent.type(screen.getByLabelText(/Reason/), "phoned the reporter");
    await userEvent.click(confirm);
    await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
    const sent = calls.find((c) => c.method === "POST")!;
    expect(sent.path).toBe("/reports/r1/review");
    expect(sent.body).toMatchObject({ action: "create_incident", reason: "phoned the reporter", incident: { people_affected: 7, urgency: null } });
  });
});
