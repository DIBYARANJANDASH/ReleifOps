import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { api } from "../src/api/client";
import { AuthProvider } from "../src/auth";
import { server, show } from "./helpers";

const me = { user: { id: "me", email: "a@b.org", display_name: "A", roles: [] }, organization_id: "o", organization_name: "Org" };

describe("AuthProvider", () => {
  it("shows the login form once when signed out, without refetching forever", async () => {
    const calls = server(() => [401, { error: { message: "Sign in to continue." } }]);
    show(<AuthProvider>private</AuthProvider>);
    expect(await screen.findByRole("button", { name: "Sign in" })).toBeInTheDocument();
    await new Promise((r) => setTimeout(r, 100));
    expect(calls).toHaveLength(1);
  });

  it("returns to the login form when the session expires", async () => {
    let signedIn = true;
    server(() => (signedIn ? [200, me] : [401, { error: { message: "Sign in to continue." } }]));
    show(<AuthProvider>private content</AuthProvider>);
    expect(await screen.findByText("private content")).toBeInTheDocument();
    signedIn = false;
    await api("/reports").catch(() => {});
    await waitFor(() => expect(screen.queryByText("private content")).not.toBeInTheDocument());
    expect(await screen.findByRole("button", { name: "Sign in" })).toBeInTheDocument();
  });
});
