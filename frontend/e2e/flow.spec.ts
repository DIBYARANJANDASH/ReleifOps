import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

import { env, python } from "../playwright.config";

const backend = path.resolve(import.meta.dirname, "../../backend");
const run = (args: string[]) =>
  execFileSync(python, args, { cwd: backend, env: { ...env, PYTHONPATH: backend } });

async function signIn(page: Page, name: string) {
  await page.goto("/");
  await page.getByLabel("Email").fill(`${name}@demo.example`);
  await page.getByLabel("Password").fill("e2e-only-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
}

test.beforeAll(() => {
  run([path.resolve(import.meta.dirname, "reset.py")]);
});

test("a report becomes a verified incident only through a coordinator", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  // No requests leave this machine during the test.
  await page.route(/tile\.openstreetmap\.org/, (route) => route.abort());

  await signIn(page, "volunteer");
  const text = "E2E: house fire at the corner shop, 3 people trapped";
  await page.getByLabel("What is happening?").fill(text);
  await page.getByRole("button", { name: "Pick on map" }).click();
  await page.locator(".leaflet-container").click({ position: { x: 200, y: 120 } });
  await page.getByLabel(/Photos or documents/).setInputFiles({
    name: "note.txt", mimeType: "text/plain", buffer: Buffer.from("Neighbour reports smoke"),
  });
  await page.getByRole("button", { name: "Send report" }).click();
  await expect(page.getByRole("status")).toContainText("unverified");
  await expect(page.getByRole("link", { name: "Verification" })).toHaveCount(0);
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();

  run(["-m", "app.worker", "--once"]);

  await signIn(page, "coordinator");
  await page.getByRole("link", { name: "Verification" }).click();
  await page.getByRole("list", { name: "Report queue" }).getByRole("button", { name: /corner shop/ }).click();
  await expect(page.getByRole("heading", { name: "Extracted details" })).toBeVisible();
  await expect(page.getByLabel("Incident type")).toHaveValue("fire");
  await expect(page.getByRole("link", { name: /Evidence 1/ })).toBeVisible();
  await page.getByRole("button", { name: "Create incident" }).click();
  await page.getByLabel(/Reason/).fill("Called the reporter back");
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(page.getByRole("list", { name: "Report queue" }).getByText(/corner shop/)).toHaveCount(0);

  await page.getByRole("link", { name: "Incident Desk" }).click();
  const queue = page.getByRole("list", { name: "Incident queue" });
  await queue.getByRole("button", { name: /corner shop/ }).click();
  await expect(page.locator(".pin-selected")).toHaveCount(1);
  await page.getByRole("button", { name: "Recalculate priority" }).click();
  await expect(page.getByText(/ruleset v1/)).toBeVisible();
  await page.getByRole("button", { name: "Verify", exact: true }).click();
  await page.getByLabel(/Reason/).fill("Fire service confirmed");
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(page.getByText(/Unverified → Verified by you/)).toBeVisible();
  await page.screenshot({ path: "test-results/incident-desk.png" });

  // The coordinator records a need and asks for a plan, but cannot approve it.
  const addNeed = page.getByRole("form", { name: "Add need" });
  await addNeed.getByLabel("Resource").selectOption("food");
  await addNeed.getByLabel("Quantity needed").fill("30");
  await addNeed.getByRole("button", { name: "Add need" }).click();
  await expect(page.getByText("Food: 30 (0 allocated)")).toBeVisible();
  await page.getByRole("link", { name: "Allocation" }).click();
  await page.getByRole("button", { name: "Generate plan" }).click();
  const plan = page.getByRole("article", { name: "Proposal" });
  await expect(plan.getByRole("cell", { name: "SYNTHETIC North depot" })).toBeVisible();
  await expect(plan.getByRole("button", { name: "Approve plan" })).toHaveCount(0);
  await plan.getByRole("button", { name: "Route" }).click();
  await expect(plan.getByText(/straight-line estimate, /).first()).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();

  await signIn(page, "manager");
  await page.getByRole("link", { name: "Allocation" }).click();
  await plan.getByRole("button", { name: "Approve plan" }).click();
  await page.getByLabel(/Reason/).fill("Stock counted this morning");
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(page.getByText(/30 × Food from SYNTHETIC North depot: Open/)).toBeVisible();
  await page.screenshot({ path: "test-results/allocation.png", fullPage: true });
  await page.getByRole("link", { name: "Resources" }).click();
  await expect(page.getByRole("heading", { name: "Food at SYNTHETIC North depot" })).toBeVisible();
  await expect(page.getByText("90 available")).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();

  // A situation report is exportable only after approval.
  await signIn(page, "coordinator");
  await page.getByRole("link", { name: "Situation", exact: true }).click();
  await page.getByRole("button", { name: "Generate draft" }).click();
  const report = page.getByRole("article", { name: "Situation report" });
  await expect(report.getByText(/Fire.*3 people affected/)).toBeVisible();
  await expect(report.getByRole("link", { name: /Export/ })).toHaveCount(0);
  await report.getByRole("button", { name: "Approve report" }).click();
  await page.getByLabel(/Reason/).fill("Checked against sources");
  await page.getByRole("button", { name: "Confirm" }).click();
  const download = page.waitForEvent("download");
  await report.getByRole("link", { name: /Export/ }).click();
  expect((await download).suggestedFilename()).toMatch(/^situation-report-.*\.md$/);
  await page.screenshot({ path: "test-results/situation.png" });

  await page.getByRole("link", { name: "Overview" }).click();
  await expect(page.getByRole("heading", { name: "Priority incidents" })).toBeVisible();
  await expect(page.getByRole("link", { name: /corner shop/ })).toBeVisible();
  await page.screenshot({ path: "test-results/overview.png" });
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();

  await signIn(page, "admin");
  await page.getByRole("link", { name: "Administration" }).click();
  const add = page.getByRole("form", { name: "Add user" });
  await add.getByLabel("Name").fill("New Responder");
  await add.getByLabel("Email").fill("new@demo.example");
  await add.getByLabel(/Initial password/).fill("another-long-password");
  await add.getByRole("button", { name: "Add user" }).click();
  await expect(page.getByRole("heading", { name: /New Responder/ })).toBeVisible();
  expect(errors).toEqual([]);
});
