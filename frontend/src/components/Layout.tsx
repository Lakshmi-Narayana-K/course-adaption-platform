import { Activity, BookOpen, CalendarDays, Gauge, GraduationCap, Inbox, Layers, LogOut, Menu, PackageCheck, Rocket, Settings, Truck, Users, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import type { ComponentType } from "react";
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";

import type { Permission, Role } from "../api/types";
import { useAuth, useCan, useCurrentUser } from "../auth/AuthContext";
import { EASE_OUT } from "../lib/motion";
import { NotificationBell } from "./NotificationBell";

interface NavItem {
  to: string;
  label: string;
  icon: ComponentType<{ className?: string }>;
  hint: Record<Role, string>;
  permission?: Permission;
}

interface NavSection {
  title: string;
  numbered?: boolean;
  items: NavItem[];
}

const sameForAll = (text: string): Record<Role, string> => ({
  csi_admin: text,
  csi_member: text,
  university_admin: text,
  university_member: text,
  platform_admin: text,
  content_team: text,
  program_ops: text,
  instructor_ops: text,
});

/** Sidebar follows the work: a course document is uploaded, sent to each university, prepared by content, then loaded into TeachOS by Program Ops. */
const NAV: NavSection[] = [
  {
    title: "Overview",
    items: [
      { to: "/dashboard", label: "Dashboard", icon: Gauge, permission: "view_dashboard", hint: sameForAll("Where everything stands") },
      { to: "/transactions", label: "Transactions", icon: Activity, permission: "view_dashboard", hint: sameForAll("All portal activity in one place") },
      { to: "/approvals", label: "Approvals", icon: Inbox, permission: "approve_outgoing", hint: sameForAll("What coordinators asked me") },
      { to: "/content", label: "Content queue", icon: PackageCheck, permission: "prepare_content", hint: sameForAll("Build, load, submit Prod Sequence") },
      { to: "/program-ops", label: "Program Ops", icon: Rocket, permission: "load_teachos", hint: sameForAll("Load Prod Sequence in TeachOS") },
      { to: "/delivery", label: "Delivery", icon: Truck, permission: "view_delivery", hint: sameForAll("Live courses & delivery feedback") },
    ],
  },
  {
    title: "Flow",
    numbered: true,
    items: [
      {
        to: "/courses",
        label: "Courses",
        icon: BookOpen,
        hint: {
          csi_admin: "Monitor courses and documents",
          csi_member: "Upload, edit, send to universities",
          university_admin: "Courses sent to you",
          university_member: "Courses sent to you",
          platform_admin: "NIAT course documents",
          content_team: "Approved course documents",
          program_ops: "Course documents",
          instructor_ops: "NIAT catalog (read-only)",
        },
      },
      {
        to: "/rollouts",
        label: "Rollouts",
        icon: Layers,
        hint: {
          csi_admin: "Monitor every rollout",
          csi_member: "Prep, send, review slots, hand over",
          university_admin: "Approve or request edits",
          university_member: "Review and comment",
          platform_admin: "Each university's progress",
          content_team: "Your team's rollouts",
          program_ops: "Every university's rollout",
          instructor_ops: "Assigned universities",
        },
      },
    ],
  },
  {
    title: "Directory",
    items: [
      { to: "/calendars", label: "Term calendars", icon: CalendarDays, permission: "view_internal", hint: sameForAll("Teaching days & slot buffers") },
      { to: "/batches", label: "Batches", icon: GraduationCap, permission: "manage_batches", hint: sameForAll("Intake groups, curriculum & rollover") },
      { to: "/contacts", label: "Contacts", icon: Users, permission: "view_internal", hint: sameForAll("University people CSI works with") },
      {
        to: "/platform-admin",
        label: "Platform admin",
        icon: Settings,
        permission: "manage_platform",
        hint: sameForAll("Archive test data and manage roles"),
      },
    ],
  },
];

export function Layout() {
  const user = useCurrentUser();
  const can = useCan();
  const { logout } = useAuth();
  const location = useLocation();
  const sections = NAV.map((navSection) => ({ ...navSection, items: navSection.items.filter((item) => !item.permission || can(item.permission)) })).filter(
    (navSection) => navSection.items.length,
  );
  const section = `/${location.pathname.split("/")[1] ?? ""}`;
  const readOnly = !user.permissions.some((permission) => !permission.startsWith("view_"));
  const [navOpen, setNavOpen] = useState(false);

  useEffect(() => {
    setNavOpen(false);
  }, [location.pathname]);

  const navInner = (
    <>
        <div className="flex shrink-0 items-start justify-between gap-2 border-b border-gray-100 px-4 py-4">
          <div>
            <div className="text-sm font-semibold text-blue-700">Course Adaptation</div>
            <div className="text-xs text-gray-500">{user.university?.name ?? user.program?.code ?? "Platform"}</div>
          </div>
          <NotificationBell />
        </div>
        <nav className="flex-1 space-y-4 overflow-y-auto p-2">
          {sections.map((navSection) => (
            <div key={navSection.title}>
              <div className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wide text-gray-400">{navSection.title}</div>
              <div className="space-y-0.5">
                {navSection.items.map(({ to, label, icon: Icon, hint }, index) => (
                  <NavLink
                    key={to}
                    to={to}
                    aria-label={label}
                    className={({ isActive }) => `relative flex items-start gap-2.5 rounded-md px-3 py-2 text-sm ${isActive ? "text-blue-700" : "text-gray-600 hover:bg-gray-50"}`}
                  >
                    {section === to && <motion.span layoutId="nav-active" className="absolute inset-0 rounded-md bg-blue-50" transition={{ duration: 0.25, ease: EASE_OUT }} />}
                    {navSection.numbered ? (
                      <span
                        className={`relative mt-0.5 flex size-4 shrink-0 items-center justify-center rounded-full text-[10px] font-semibold ${section === to ? "bg-blue-600 text-white" : "bg-gray-200 text-gray-600"}`}
                      >
                        {index + 1}
                      </span>
                    ) : (
                      <Icon className="relative mt-0.5 h-4 w-4 shrink-0" />
                    )}
                    <span className="relative min-w-0">
                      <span className={`block ${section === to ? "font-medium" : ""}`}>{label}</span>
                      <span className="block text-xs leading-snug text-gray-500">{hint[user.role]}</span>
                    </span>
                  </NavLink>
                ))}
              </div>
            </div>
          ))}
        </nav>
        <div className="shrink-0 border-t border-gray-100 p-3 text-xs">
          <div className="font-medium text-gray-800">{user.full_name}</div>
          <div className="text-gray-500">
            {user.role_display}
            {user.university ? ` · ${user.university.code}` : ""}
          </div>
          {readOnly && <div className="mt-1 text-amber-600">Read-only access</div>}
          <button type="button" onClick={() => void logout()} className="mt-2 inline-flex items-center gap-1 text-gray-500 hover:text-gray-800">
            <LogOut className="h-3.5 w-3.5" /> Sign out
          </button>
          <div className="mt-2 text-[10px] text-gray-400">v{__APP_VERSION__}</div>
        </div>
    </>
  );

  return (
    <div className="flex h-screen overflow-hidden bg-gray-50">
      <aside className="hidden h-full w-60 shrink-0 flex-col border-r border-gray-200 bg-white md:flex">{navInner}</aside>
      <AnimatePresence>
        {navOpen && (
          <>
            <motion.button
              type="button"
              aria-label="Close menu"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="fixed inset-0 z-40 bg-black/40 md:hidden"
              onClick={() => setNavOpen(false)}
            />
            <motion.aside
              initial={{ x: "-100%" }}
              animate={{ x: 0 }}
              exit={{ x: "-100%" }}
              transition={{ duration: 0.25, ease: EASE_OUT }}
              className="fixed inset-y-0 left-0 z-50 flex w-60 flex-col border-r border-gray-200 bg-white shadow-xl md:hidden"
            >
              <button type="button" aria-label="Close navigation" className="absolute right-2 top-3 rounded-md p-1.5 text-gray-500 hover:bg-gray-100" onClick={() => setNavOpen(false)}>
                <X className="size-5" />
              </button>
              {navInner}
            </motion.aside>
          </>
        )}
      </AnimatePresence>
      <main className="min-w-0 flex-1 overflow-y-auto p-4 md:p-6">
        <button
          type="button"
          className="mb-3 inline-flex items-center gap-2 rounded-md border border-gray-200 bg-white px-3 py-2 text-sm text-gray-700 shadow-sm md:hidden"
          onClick={() => setNavOpen(true)}
        >
          <Menu className="size-4" /> Menu
        </button>
        <motion.div key={location.pathname} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.2, ease: EASE_OUT }}>
          <Outlet />
        </motion.div>
      </main>
    </div>
  );
}
