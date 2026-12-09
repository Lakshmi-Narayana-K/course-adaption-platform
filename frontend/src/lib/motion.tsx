import { ChevronDown } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import type { ReactNode } from "react";

import { cx } from "./tremor/cx";

export const EASE_OUT = [0.22, 1, 0.36, 1] as const;

/** Reveals and hides content by animating its height; hidden content is unmounted. */
export function Collapse({ open, children, className }: { open: boolean; children: ReactNode; className?: string }) {
  return (
    <AnimatePresence initial={false}>
      {open && (
        <motion.div
          key="collapse"
          initial={{ height: 0, opacity: 0 }}
          animate={{ height: "auto", opacity: 1 }}
          exit={{ height: 0, opacity: 0 }}
          transition={{ duration: 0.28, ease: EASE_OUT }}
          className={cx("overflow-hidden", className)}
        >
          {children}
        </motion.div>
      )}
    </AnimatePresence>
  );
}

/** Text button with a chevron that rotates with the open state. */
export function DisclosureButton({ open, onToggle, children, className }: { open: boolean; onToggle: () => void; children: ReactNode; className?: string }) {
  return (
    <button
      type="button"
      aria-expanded={open}
      onClick={onToggle}
      className={cx("inline-flex items-center gap-1 text-sm font-medium text-blue-600 hover:text-blue-700", className)}
    >
      <motion.span animate={{ rotate: open ? 180 : 0 }} transition={{ duration: 0.2 }} className="inline-flex">
        <ChevronDown className="size-4" />
      </motion.span>
      {children}
    </button>
  );
}

export function FadeIn({ children, delay = 0, className }: { children: ReactNode; delay?: number; className?: string }) {
  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3, delay, ease: EASE_OUT }} className={className}>
      {children}
    </motion.div>
  );
}

/** Staggered entrance delay for the ``index``-th item of a list, capped so long lists stay snappy. */
export function staggerIn(index: number) {
  return {
    initial: { opacity: 0, y: 6 },
    animate: { opacity: 1, y: 0 },
    transition: { duration: 0.25, delay: Math.min(index, 10) * 0.03, ease: EASE_OUT },
  };
}
