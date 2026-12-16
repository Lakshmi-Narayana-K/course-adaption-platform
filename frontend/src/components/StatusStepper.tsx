import { Check, X } from "lucide-react";
import { motion } from "motion/react";

import type { Choice } from "../api/types";
import { EASE_OUT } from "../lib/motion";
import { cx } from "../lib/tremor/cx";

/**
 * Horizontal progress through a workflow. ``complete`` marks the current (final) step as done;
 * ``failed`` renders it as a terminal negative outcome.
 */
export function StatusStepper({ steps, current, complete = false, failed = false }: { steps: Choice[]; current: string; complete?: boolean; failed?: boolean }) {
  const index = Math.max(
    steps.findIndex((step) => step.value === current),
    0,
  );
  const progress = steps.length > 1 ? index / (steps.length - 1) : 0;
  const accent = failed ? "rose" : complete ? "emerald" : "blue";

  return (
    <div className="relative px-1" aria-label="Status progress">
      <div className="absolute left-4 right-4 top-3 h-0.5 bg-gray-200" />
      <motion.div
        className={cx("absolute left-4 right-4 top-3 h-0.5 origin-left", { blue: "bg-blue-500", emerald: "bg-emerald-500", rose: "bg-rose-500" }[accent])}
        initial={{ scaleX: 0 }}
        animate={{ scaleX: progress }}
        transition={{ duration: 0.6, ease: EASE_OUT }}
      />
      <ol className="relative flex justify-between">
        {steps.map((step, position) => {
          const done = position < index || (position === index && complete);
          const active = position === index && !complete;
          const failedHere = position === index && failed;
          const cancelled = failed && position > index;
          return (
            <li key={step.value} className="flex w-24 flex-col items-center gap-1.5 text-center text-xs" aria-current={position === index ? "step" : undefined}>
              <motion.span
                initial={false}
                animate={{ scale: position === index ? 1.12 : 1 }}
                transition={{ type: "spring", stiffness: 300, damping: 20 }}
                className={cx(
                  "flex size-6 items-center justify-center rounded-full border-2 bg-white",
                  failedHere && "border-rose-500 bg-rose-500 text-white",
                  !failedHere && done && (accent === "emerald" ? "border-emerald-500 bg-emerald-500 text-white" : "border-blue-500 bg-blue-500 text-white"),
                  !failedHere && active && "border-blue-500 text-blue-600",
                  !failedHere && !done && !active && !cancelled && "border-gray-300 text-gray-300",
                  cancelled && "border-gray-200 bg-gray-50 text-gray-300",
                )}
              >
                {failedHere ? <X className="size-3.5" /> : done ? <Check className="size-3.5" /> : <span className="size-2 rounded-full bg-current" />}
              </motion.span>
              <span
                className={cx(
                  position === index ? "font-medium text-gray-900" : done ? "text-gray-700" : "text-gray-400",
                  cancelled && "text-gray-300 line-through",
                )}
              >
                {step.label}
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
