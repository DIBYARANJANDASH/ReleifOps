import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { api } from "../src/api/client";
import type { Incident, Report } from "../src/api/types";
import type { Pin } from "../src/components/Map";
import { Administration } from "../src/pages/Administration";
import { Allocation } from "../src/pages/Allocation";
import { Overview as OverviewPage } from "../src/pages/Overview";
import { IncidentDesk } from "../src/pages/IncidentDesk";
import { Login } from "../src/pages/Login";
import { Reports } from "../src/pages/Reports";
import { SituationReports } from "../src/pages/SituationReports";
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
const signedIn = vi.hoisted(() => ({ roles: ["coordinator"] }));
vi.mock("../src/auth", async (original) => ({
  can: (await original<typeof import("../src/auth")>()).can,
  useAuth: () => ({ me: { user: { id: "me", roles: signedIn.roles } } }),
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
      : /needs|tasks/.test(c.path)
        ? [200, []]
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

describe("Allocation Planning", () => {
  const proposal = (changed: string[]) => ({
    id: "p1", status: "proposed", created_at: "2026-12-31T10:00:00Z", include_unverified: false,
    changed_resource_ids: changed,
    plan: {
      status: "optimal", lines: [{ need_id: "n1", stock_id: "s1", quantity: 40, distance_m: 2500 }],
      unmet: [{ need_id: "n1", quantity: 10 }], assumptions: ["Straight lines."], warnings: [],
    },
    needs: [{ need_id: "n1", incident_id: "i1", incident_description: "Flooded ward", incident_status: "verified", priority: "high", resource_type: "food", quantity: 50 }],
    stock: [{ resource_id: "s1", depot_name: "North depot", resource_type: "food", available: 40 }],
  });
  const route = (changed: string[]) => (c: { path: string }): [number, unknown] =>
    c.path === "/allocations" ? [200, [proposal(changed)]] : [200, []];
  const open = async (roles: string[], changed: string[] = []) => {
    signedIn.roles = roles;
    server(route(changed));
    show(<Allocation />);
    return screen.findByRole("article", { name: "Proposal" });
  };

  it("offers approval to a resource manager only", async () => {
    const plan = await open(["coordinator"]);
    expect(within(plan).queryByRole("button", { name: "Approve plan" })).not.toBeInTheDocument();
    expect(within(plan).getByText(/10 × Food/)).toBeInTheDocument();
  });

  it("does not let a manager approve a plan with unsaved edits", async () => {
    const plan = await open(["resource_manager"]);
    const approve = within(plan).getByRole("button", { name: "Approve plan" });
    expect(approve).toBeEnabled();
    await userEvent.type(within(plan).getByLabelText(/Quantity from North depot/), "1");
    expect(approve).toBeDisabled();
    expect(within(plan).getByRole("button", { name: "Save edited plan" })).toBeInTheDocument();
  });

  it("blocks approval when inventory has changed", async () => {
    const plan = await open(["resource_manager"], ["s1"]);
    expect(within(plan).getByRole("alert")).toHaveTextContent(/Inventory changed/);
    expect(within(plan).getByRole("button", { name: "Approve plan" })).toBeDisabled();
  });
});

describe("Situation Reports", () => {
  const claim = { text: "Flood at Ward 7.", sources: [{ source_type: "incident", source_id: "abcdef123456", provenance: "verified", recorded_at: "2026-12-31T10:00:00Z" }] };
  const report = (status: string, outdated: string[] = []) => ({
    id: "s1", status, outdated_incident_ids: outdated,
    draft: {
      generated_at: "2026-12-31T10:00:00Z", notes: [], overview: [], verified_incidents: [claim],
      unverified_reports: [], geographic_distribution: [], resource_availability: [],
      resource_shortages: [], recent_changes: [], unresolved_issues: [],
    },
  });
  const open = async (status: string, outdated: string[] = []) => {
    signedIn.roles = ["coordinator"];
    server(() => [200, [report(status, outdated)]]);
    show(<SituationReports />);
    return screen.findByRole("article", { name: "Situation report" });
  };

  it("offers export only once approved, and links claims to sources", async () => {
    const draft = await open("draft");
    expect(within(draft).queryByRole("link", { name: /Export/ })).not.toBeInTheDocument();
    expect(within(draft).getByText("Not an official report")).toBeInTheDocument();
    expect(within(draft).getByRole("link", { name: "Incident abcdef12" })).toHaveAttribute("href", "/incidents/abcdef123456");
  });

  it("shows export on an approved report", async () => {
    const approved = await open("approved");
    expect(within(approved).getByRole("link", { name: /Export/ })).toBeInTheDocument();
  });

  it("blocks approval of an outdated draft", async () => {
    const draft = await open("draft", ["i1"]);
    expect(within(draft).getByRole("button", { name: "Approve report" })).toBeDisabled();
  });
});

describe("Overview and Administration", () => {
  it("shows shortages and priority incidents", async () => {
    signedIn.roles = ["coordinator"];
    server((c) => (c.path === "/overview" ? [200, {
      incidents_by_status: { verified: 1, unverified: 2 }, reports_awaiting_review: 4, reports_processing: 0,
      priority_incidents: [{ id: "i1", incident_type: "flood", description: "Flooded ward", status: "unverified", band: "critical" }],
      shortages: [{ resource_type: "food", needed: 30, available: 5 }], recent_activity: [],
    }] : [200, []]));
    show(<OverviewPage />);
    expect(await screen.findByText("Food: 30 needed, 5 available")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Flooded ward" })).toHaveAttribute("href", "/incidents/i1");
    expect(screen.getByText("Unverified", { selector: "span" })).toBeInTheDocument();
  });

  it("needs a reason before deactivating someone", async () => {
    const user = { id: "u2", email: "v@a.org", display_name: "Vera", roles: ["volunteer"], active: true };
    const calls = server((c) => (c.path.startsWith("/admin/users?") ? [200, [user]] : [200, []]));
    show(<Administration />);
    await userEvent.click(await screen.findByRole("button", { name: "Deactivate" }));
    expect(screen.getByRole("button", { name: "Confirm" })).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/Reason/), "left the team");
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
    expect(calls.find((c) => c.method === "PATCH")!.body).toEqual({ active: false, reason: "left the team" });
  });
});
