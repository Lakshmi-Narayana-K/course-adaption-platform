import { BookOpen, ClipboardList, Gauge, Layers, LogOut, Ruler, Users } from "lucide-react";
import type { ComponentType } from "react";
import { NavLink, Outlet } from "react-router-dom";

import type { Role } from "../api/types";
import { useAuth, useCurrentUser } from "../auth/AuthContext";

interface NavItem {
  to: string;
  label: string;
  icon: ComponentType<{ className?: string }>;
  roles?: Role[];
}

const NAV: NavItem[] = [
  { to: "/dashboard", label: "Dashboard", icon: Gauge, roles: ["csi_coordinator", "content", "team_member", "leadership"] },
  { to: "/rollouts", label: "Rollouts", icon: Layers },
  { to: "/requests", label: "Change Requests", icon: ClipboardList },
  { to: "/courses", label: "Courses", icon: BookOpen },
  { to: "/slots", label: "Slot Tracker", icon: Ruler, roles: ["csi_coordinator", "content", "team_member", "leadership"] },
  { to: "/contacts", label: "Contacts", icon: Users, roles: ["csi_coordinator", "content", "team_member", "leadership"] },
];

export function Layout() {
  const user = useCurrentUser();
  const { logout } = useAuth();
  const items = NAV.filter((item) => !item.roles || item.roles.includes(user.role));

  return (
    <div className="flex min-h-screen">
      <aside className="flex w-60 shrink-0 flex-col border-r border-slate-200 bg-white">
        <div className="border-b border-slate-100 px-4 py-4">
          <div className="text-sm font-semibold text-indigo-700">Course Adaptation</div>
          <div className="text-xs text-slate-500">{user.program?.code ?? user.university?.name ?? "Platform"}</div>
        </div>
        <nav className="flex-1 space-y-0.5 p-2">
          {items.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `flex items-center gap-2 rounded-md px-3 py-2 text-sm ${isActive ? "bg-indigo-50 font-medium text-indigo-700" : "text-slate-600 hover:bg-slate-50"}`
              }
            >
              <Icon className="h-4 w-4" />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-slate-100 p-3 text-xs">
          <div className="font-medium text-slate-800">{user.full_name}</div>
          <div className="text-slate-500">
            {user.role_display}
            {user.team ? ` · ${user.team.name}` : ""}
            {user.university ? ` · ${user.university.code}` : ""}
          </div>
          {user.is_read_only && <div className="mt-1 text-amber-600">Read-only access</div>}
          <button type="button" onClick={() => void logout()} className="mt-2 inline-flex items-center gap-1 text-slate-500 hover:text-slate-800">
            <LogOut className="h-3.5 w-3.5" /> Sign out
          </button>
        </div>
      </aside>
      <main className="min-w-0 flex-1 p-6">
        <Outlet />
      </main>
    </div>
  );
}
