import { Bell } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { Inbox, Notification } from "../api/types";
import { formatActor, timeSince } from "../lib/format";
import { EASE_OUT } from "../lib/motion";
import { useApi } from "../lib/useApi";

const POLL_MS = 30_000;

/** In-app inbox: unread count on the bell, latest notifications in a dropdown. */
export function NotificationBell() {
  const inbox = useApi(() => api.get<Inbox>("/notifications/"), []);
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const panel = useRef<HTMLDivElement>(null);
  const { reload } = inbox;

  useEffect(() => {
    const timer = window.setInterval(() => void reload(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [reload]);

  useEffect(() => {
    void reload();
  }, [location.pathname, reload]);

  useEffect(() => {
    if (!open) return;
    const close = (event: MouseEvent) => {
      if (!panel.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  const unread = inbox.data?.unread_count ?? 0;

  const markRead = async (ids: string[]) => {
    await api.post("/notifications/read/", { ids });
    await reload();
  };

  const openItem = async (item: Notification) => {
    setOpen(false);
    if (!item.read_at) await markRead([item.id]);
    navigate(item.rollout ? `/rollouts/${item.rollout}` : `/courses/${item.course}`);
  };

  return (
    <div ref={panel} className="relative">
      <button
        type="button"
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        onClick={() => setOpen((value) => !value)}
        className="relative rounded-md p-1.5 text-gray-500 hover:bg-gray-100 hover:text-gray-800"
      >
        <Bell className="size-4" />
        {unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex min-w-4 items-center justify-center rounded-full bg-rose-500 px-1 text-[10px] font-semibold leading-4 text-white">
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, y: -4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.15, ease: EASE_OUT }}
            className="fixed left-4 right-4 top-14 z-50 rounded-md border border-gray-200 bg-white shadow-lg sm:absolute sm:left-0 sm:right-auto sm:top-9 sm:w-80"
          >
            <div className="flex items-center justify-between border-b border-gray-100 px-3 py-2">
              <span className="text-sm font-medium text-gray-800">Notifications</span>
              {unread > 0 && (
                <button type="button" onClick={() => void markRead([])} className="text-xs text-blue-600 hover:underline">
                  Mark all read
                </button>
              )}
            </div>
            <ol className="max-h-96 overflow-y-auto">
              {inbox.data?.results.length ? (
                inbox.data.results.map((item) => (
                  <li key={item.id}>
                    <button type="button" onClick={() => void openItem(item)} className="flex w-full gap-2 px-3 py-2 text-left hover:bg-gray-50">
                      <span className={`mt-1.5 size-1.5 shrink-0 rounded-full ${item.read_at ? "bg-transparent" : "bg-blue-500"}`} />
                      <span className="min-w-0">
                        <span className={`block text-sm ${item.read_at ? "text-gray-600" : "font-medium text-gray-900"}`}>{item.title}</span>
                        {item.detail && <span className="mt-0.5 line-clamp-3 block whitespace-pre-line break-words text-xs text-gray-600">{item.detail}</span>}
                        <span className="block text-xs text-gray-400">
                          {formatActor(item.actor)} · {timeSince(item.created_at)}
                        </span>
                      </span>
                    </button>
                  </li>
                ))
              ) : (
                <li className="px-3 py-6 text-center text-sm text-gray-400">You're all caught up.</li>
              )}
            </ol>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
