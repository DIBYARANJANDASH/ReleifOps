import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, type ReactNode } from "react";

import { api, SIGNED_OUT } from "./api/client";
import type { Me, Role } from "./api/types";
import { Login } from "./pages/Login";

// These only decide what to show. The server enforces every permission.
export const can = {
  admin: (roles: Role[]) => roles.includes("admin"),
  editInventory: (roles: Role[]) => roles.includes("resource_manager"),
  plan: (roles: Role[]) => roles.some((r) => r === "coordinator" || r === "resource_manager"),
  approveAllocation: (roles: Role[]) => roles.includes("resource_manager"),
  review: (roles: Role[]) => roles.includes("coordinator"),
  viewIncidents: (roles: Role[]) =>
    roles.some((r) => ["coordinator", "resource_manager", "admin"].includes(r)),
};

const AuthContext = createContext<{ me: Me; signOut: () => Promise<void> } | null>(null);

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth needs AuthProvider");
  return value;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<Me>("/auth/me"), retry: false });

  useEffect(() => {
    // Drop everything cached, so the next person cannot see it.
    const clear = () => {
      // Only when someone was signed in: otherwise the 401 from /auth/me would reset and
      // refetch itself forever.
      if (!client.getQueryData(["me"])) return;
      client.removeQueries({ predicate: (q) => q.queryKey[0] !== "me" });
      client.resetQueries({ queryKey: ["me"] });
    };
    window.addEventListener(SIGNED_OUT, clear);
    return () => window.removeEventListener(SIGNED_OUT, clear);
  }, [client]);

  if (me.isPending) return <p className="p-6">Loading…</p>;
  if (!me.data) return <Login onSignedIn={(data) => client.setQueryData(["me"], data)} />;

  const signOut = async () => {
    await api("/auth/logout", { method: "POST" });
    client.clear();
    window.location.assign("/");
  };
  return <AuthContext.Provider value={{ me: me.data, signOut }}>{children}</AuthContext.Provider>;
}
