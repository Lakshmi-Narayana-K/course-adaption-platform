import { MessageSquare } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { EASE_OUT } from "../lib/motion";
import { cx } from "../lib/tremor/cx";

const STORAGE_KEY = "activity-panel-open";
const PANEL_WIDTH = 416;
const SLIDE = { duration: 0.35, ease: EASE_OUT };

function useWideScreen(): boolean {
  const query = "(min-width: 1024px)";
  const [wide, setWide] = useState(() => typeof window !== "undefined" && window.matchMedia?.(query).matches === true);
  useEffect(() => {
    const media = window.matchMedia?.(query);
    if (!media) return;
    const update = () => setWide(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  return wide;
}

/** Whether the activity panel is open; remembered across pages, and Esc closes it. */
export function useSidePanel(): [boolean, (open: boolean) => void] {
  const [open, setOpenState] = useState(() => localStorage.getItem(STORAGE_KEY) !== "closed");
  const setOpen = useCallback((value: boolean) => {
    localStorage.setItem(STORAGE_KEY, value ? "open" : "closed");
    setOpenState(value);
  }, []);
  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !document.querySelector("[role=dialog]")) setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, setOpen]);
  return [open, setOpen];
}

export function SidePanelToggle({ open, onToggle, label = "Activity" }: { open: boolean; onToggle: () => void; label?: string }) {
  return (
    <button
      type="button"
      aria-pressed={open}
      onClick={onToggle}
      className={cx(
        "inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium ring-1 ring-inset transition-colors",
        open ? "bg-blue-50 text-blue-700 ring-blue-600/30" : "bg-white text-gray-700 ring-gray-300 hover:bg-gray-50",
      )}
    >
      <MessageSquare className="size-4" />
      {label}
    </button>
  );
}

/**
 * Page content with a panel docked to the right. On wide screens the content makes room and the
 * panel stays in view while the page scrolls; on narrow screens it slides over the page.
 */
export function SidePanelLayout({ open, onClose, panel, children }: { open: boolean; onClose: () => void; panel: ReactNode; children: ReactNode }) {
  const wide = useWideScreen();
  if (!wide) {
    return (
      <>
        {children}
        <AnimatePresence>
          {open && (
            <motion.div key="backdrop" className="fixed inset-0 z-30 bg-gray-950/20" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onMouseDown={onClose}>
              <motion.aside
                initial={{ x: "100%" }}
                animate={{ x: 0 }}
                exit={{ x: "100%" }}
                transition={SLIDE}
                onMouseDown={(event) => event.stopPropagation()}
                className="absolute inset-y-0 right-0 w-full max-w-md p-2"
              >
                {panel}
              </motion.aside>
            </motion.div>
          )}
        </AnimatePresence>
      </>
    );
  }
  return (
    <div className="flex items-start">
      <div className="min-w-0 flex-1">{children}</div>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            key="panel"
            initial={{ width: 0, opacity: 0 }}
            animate={{ width: PANEL_WIDTH + 24, opacity: 1 }}
            exit={{ width: 0, opacity: 0 }}
            transition={SLIDE}
            className="sticky top-0 shrink-0 overflow-hidden"
          >
            <motion.aside
              initial={{ x: 40 }}
              animate={{ x: 0 }}
              exit={{ x: 40 }}
              transition={SLIDE}
              style={{ width: PANEL_WIDTH }}
              className="ml-6 h-[calc(100vh-3rem)]"
            >
              {panel}
            </motion.aside>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
