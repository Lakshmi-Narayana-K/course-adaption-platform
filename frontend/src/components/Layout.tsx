import { BookOpen, ClipboardList, Gauge, Layers, LogOut, Users } from "lucide-react";
import { motion } from "motion/react";
import type { ComponentType } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";

import type { Permission } from "../api/types";
import { useAuth, useCan, useCurrentUser } from "../auth/AuthContext";
import { EASE_OUT } from "../lib/motion";

interface NavItem {
  to: string;
  label: string;
  icon: ComponentType<{ className?: string }>;
  permission?: Permission;
}

const NAV: NavItem[] = [
  { to: "/dashboard", label: "Dashboard", icon: Gauge, permission: "view_dashboard" },
  { to: "/rollouts", label: "Rollouts", icon: Layers },
  { to: "/requests", label: "Change Requests", icon: ClipboardList },
  { to: "/courses", label: "Courses", icon: BookOpen },
  { to: "/contacts", label: "Contacts", icon: Users, permission: "view_internal" },
];

export function Layout() {
  const user = useCurrentUser();
  const can = useCan();
  const { logout } = useAuth();
  const location = useLocation();
  const items = NAV.filter((item) => !item.permission || can(item.permission));
  const section = `/${location.pathname.split("/")[1] ?? ""}`;
  const readOnly = !user.permissions.some((permission) => !permission.startsWith("view_"));

  return (
    <div className="flex min-h-screen">
      <aside className="flex w-60 shrink-0 flex-col border-r border-gray-200 bg-white">
        <div className="border-b border-gray-100 px-4 py-4">
          <div className="text-sm font-semibold text-blue-700">Course Adaptation</div>
          <div className="text-xs text-gray-500">{user.university?.name ?? user.program?.code ?? "Platform"}</div>
        </div>
        <nav className="flex-1 space-y-0.5 p-2">
          {items.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) => `relative flex items-center gap-2 rounded-md px-3 py-2 text-sm ${isActive ? "font-medium text-blue-700" : "text-gray-600 hover:bg-gray-50"}`}
            >
              {section === to && <motion.span layoutId="nav-active" className="absolute inset-0 rounded-md bg-blue-50" transition={{ duration: 0.25, ease: EASE_OUT }} />}
              <Icon className="relative h-4 w-4" />
              <span className="relative">{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-gray-100 p-3 text-xs">
          <div className="font-medium text-gray-800">{user.full_name}</div>
          <div className="text-gray-500">
            {user.role_display}
            {user.university ? ` · ${user.university.code}` : ""}
          </div>
          {readOnly && <div className="mt-1 text-amber-600">Read-only access</div>}
          <button type="button" onClick={() => void logout()} className="mt-2 inline-flex items-center gap-1 text-gray-500 hover:text-gray-800">
            <LogOut className="h-3.5 w-3.5" /> Sign out
          </button>
        </div>
      </aside>
      <main className="min-w-0 flex-1 p-6">
        <motion.div key={location.pathname} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.25, ease: EASE_OUT }}>
          <Outlet />
        </motion.div>
      </main>
    </div>
  );
}
