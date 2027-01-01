import { NavLink, Navigate, Route, Routes } from "react-router-dom";

import { can, useAuth } from "./auth";
import { ChangePassword } from "./components/ChangePassword";
import { label } from "./components/ui";
import { IncidentDesk } from "./pages/IncidentDesk";
import { Administration } from "./pages/Administration";
import { Allocation } from "./pages/Allocation";
import { IncidentPage } from "./pages/IncidentDetail";
import { Overview } from "./pages/Overview";
import { Resources } from "./pages/Resources";
import { SituationReports } from "./pages/SituationReports";
import { Reports } from "./pages/Reports";
import { Verification } from "./pages/Verification";

export function App() {
  const { me, signOut } = useAuth();
  const roles = me.user.roles;
  const links = [
    can.viewIncidents(roles) && { to: "/overview", text: "Overview" },
    can.viewIncidents(roles) && { to: "/incidents", text: "Incident Desk" },
    can.review(roles) && { to: "/verification", text: "Verification" },
    can.viewIncidents(roles) && { to: "/resources", text: "Resources" },
    can.viewIncidents(roles) && { to: "/allocation", text: "Allocation" },
    can.viewIncidents(roles) && { to: "/situation", text: "Situation" },
    { to: "/reports", text: "Reports" },
    can.admin(roles) && { to: "/admin", text: "Administration" },
  ].filter(Boolean) as { to: string; text: string }[];

  return (
    <>
      <header className="flex flex-wrap items-center gap-4 border-b border-slate-300 bg-white px-4 py-2">
        <strong>ReliefOps</strong>
        <nav className="flex gap-3">
          {links.map((link) => (
            <NavLink key={link.to} to={link.to}
              className={({ isActive }) => (isActive ? "font-bold" : "")}>{link.text}</NavLink>
          ))}
        </nav>
        <span className="ml-auto text-sm">
          {me.user.display_name} · {roles.map(label).join(", ")} · {me.organization_name}
        </span>
        <ChangePassword />
        <button className="btn" onClick={signOut}>Sign out</button>
      </header>
      <main className="p-4">
        <Routes>
          <Route path="/reports" element={<Reports />} />
          {can.viewIncidents(roles) && <Route path="/incidents" element={<IncidentDesk />} />}
          {can.viewIncidents(roles) && <Route path="/incidents/:id" element={<IncidentPage />} />}
          {can.viewIncidents(roles) && <Route path="/resources" element={<Resources />} />}
          {can.viewIncidents(roles) && <Route path="/allocation" element={<Allocation />} />}
          {can.viewIncidents(roles) && <Route path="/situation" element={<SituationReports />} />}
          {can.viewIncidents(roles) && <Route path="/overview" element={<Overview />} />}
          {can.admin(roles) && <Route path="/admin" element={<Administration />} />}
          {can.review(roles) && <Route path="/verification" element={<Verification />} />}
          <Route path="*" element={<Navigate to={links[0].to} replace />} />
        </Routes>
      </main>
    </>
  );
}
