import { AlertTriangle, ChevronDown, Loader2, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";

import type { ContentStage, Meta, RolloutStatus, SlaStatus } from "../api/types";
import { humanize } from "../lib/format";
import { rolloutStatusLabel } from "../lib/statusLabels";
import { Collapse, EASE_OUT } from "../lib/motion";
import { cx } from "../lib/tremor/cx";
import { Badge as TremorBadge, type BadgeProps } from "./tremor/Badge";
import { Button as TremorButton, type ButtonProps } from "./tremor/Button";
import { Card as TremorCard } from "./tremor/Card";
import { Input as TremorInput } from "./tremor/Input";
import { SelectNative } from "./tremor/SelectNative";
import { Table as TremorTable, TableBody, TableCell, TableHead, TableHeaderCell, TableRoot, TableRow } from "./tremor/Table";
import { Textarea } from "./tremor/Textarea";

type Variant = "primary" | "secondary" | "danger" | "ghost";

const BUTTON_VARIANTS: Record<Variant, ButtonProps["variant"]> = {
  primary: "primary",
  secondary: "secondary",
  danger: "destructive",
  ghost: "ghost",
};

export function Button({
  variant = "primary",
  busy = false,
  type = "button",
  className,
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; busy?: boolean }) {
  return (
    <TremorButton type={type} variant={BUTTON_VARIANTS[variant]} isLoading={busy} className={cx("gap-1.5 px-3 py-1.5", className)} {...props}>
      {children}
    </TremorButton>
  );
}

export function Card({
  title,
  actions,
  children,
  className,
  collapsible = false,
  defaultOpen = true,
}: {
  title?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  collapsible?: boolean;
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const body = <div className="p-4">{children}</div>;
  return (
    <TremorCard asChild className={cx("p-0", className)}>
      <section>
        {(title || actions) && (
          <header className={cx("flex items-center justify-between gap-2 px-4 py-3", open && "border-b border-gray-100")}>
            {collapsible ? (
              <button type="button" aria-expanded={open} onClick={() => setOpen((value) => !value)} className="flex items-center gap-1.5 text-sm font-semibold text-gray-900">
                <motion.span animate={{ rotate: open ? 0 : -90 }} transition={{ duration: 0.2 }} className="inline-flex text-gray-400">
                  <ChevronDown className="size-4" />
                </motion.span>
                {title}
              </button>
            ) : (
              <h2 className="text-sm font-semibold text-gray-900">{title}</h2>
            )}
            <div className="flex items-center gap-2">{actions}</div>
          </header>
        )}
        {collapsible ? <Collapse open={open}>{body}</Collapse> : body}
      </section>
    </TremorCard>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold text-gray-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-gray-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}

const STATUS_TONES: Record<RolloutStatus, string> = {
  adaptation_requested: "bg-purple-50 text-purple-800 ring-purple-600/30",
  adaptation_declined: "bg-gray-100 text-gray-600 ring-gray-500/30",
  preparing_for_university: "bg-slate-100 text-slate-800 ring-slate-600/30",
  awaiting_csi_head: "bg-violet-50 text-violet-800 ring-violet-600/30",
  csi_head_changes_requested: "bg-orange-50 text-orange-800 ring-orange-600/30",
  awaiting_university_review: "bg-sky-50 text-sky-800 ring-sky-600/30",
  university_edits_requested: "bg-amber-50 text-amber-800 ring-amber-600/30",
  approved_by_university: "bg-blue-50 text-blue-800 ring-blue-600/30",
  with_content_team: "bg-teal-50 text-teal-800 ring-teal-600/30",
  csi_sequence_review: "bg-fuchsia-50 text-fuchsia-800 ring-fuchsia-600/30",
  with_program_ops: "bg-indigo-50 text-indigo-800 ring-indigo-600/30",
  live: "bg-emerald-50 text-emerald-800 ring-emerald-600/30",
  completed: "bg-gray-100 text-gray-700 ring-gray-400/30",
};

/** @deprecated Use rolloutStatusLabel(meta, …) from ../lib/statusLabels — kept for CSV/filters without meta. */
export const STATUS_LABELS: Record<RolloutStatus, string> = {
  adaptation_requested: "Adaptation requested",
  adaptation_declined: "Adaptation declined",
  preparing_for_university: "Preparing for university",
  awaiting_csi_head: "Awaiting CSI Head approval",
  csi_head_changes_requested: "Changes requested by CSI Head",
  awaiting_university_review: "Awaiting university review",
  university_edits_requested: "Edits requested by university",
  approved_by_university: "Approved by university",
  with_content_team: "With content team",
  csi_sequence_review: "CSI sequence & slot review",
  with_program_ops: "With Program Ops (TeachOS)",
  live: "Live",
  completed: "Completed",
};

export const CONTENT_STAGE_LABELS: Record<ContentStage, string> = {
  course_creation: "Course creation",
  portal_loading: "Loading on learning.ccbp",
  prod_sequence_prep: "Preparing Prod Sequence",
  fixing_issues: "Adjusting slots / content",
};

/** With the content team, the pill appends the content stage from /meta/ enums. */
export function StatusPill({
  status,
  label,
  stage,
  meta = null,
}: {
  status: string;
  label?: string;
  stage?: ContentStage | "" | null;
  meta?: Meta | null;
}) {
  const withStage = status === "with_content_team" && stage;
  const resolved =
    label ?? (meta ? rolloutStatusLabel(meta, status, stage) : (STATUS_LABELS[status as RolloutStatus] ?? humanize(status)));
  return (
    <TremorBadge variant="neutral" className={cx("py-0.5", STATUS_TONES[status as RolloutStatus], withStage && stage === "fixing_issues" && "bg-amber-50 text-amber-800 ring-amber-600/30")}>
      {resolved}
    </TremorBadge>
  );
}

const SLA_VARIANTS: Record<SlaStatus, BadgeProps["variant"]> = {
  on_track: "success",
  at_risk: "warning",
  breached: "error",
  met: "default",
};

const SLA_LABELS: Record<SlaStatus, string> = {
  on_track: "On track",
  at_risk: "At risk",
  breached: "Breached",
  met: "Met",
};

export function SlaPill({ status }: { status: SlaStatus }) {
  return (
    <TremorBadge variant={SLA_VARIANTS[status]} className="py-0.5">
      SLA: {SLA_LABELS[status]}
    </TremorBadge>
  );
}

const BADGE_VARIANTS: Record<"slate" | "indigo" | "rose" | "amber" | "emerald", BadgeProps["variant"]> = {
  slate: "neutral",
  indigo: "default",
  rose: "error",
  amber: "warning",
  emerald: "success",
};

export function Badge({ children, tone = "slate" }: { children: ReactNode; tone?: "slate" | "indigo" | "rose" | "amber" | "emerald" }) {
  return (
    <TremorBadge variant={BADGE_VARIANTS[tone]} className="py-0.5">
      {children}
    </TremorBadge>
  );
}

export function Spinner({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 py-6 text-sm text-gray-500">
      <Loader2 className="size-4 animate-spin" /> {label}
    </div>
  );
}

export function ErrorBanner({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <div role="alert" className="flex items-start gap-2 rounded-md bg-red-50 px-3 py-2 text-sm text-red-900 ring-1 ring-inset ring-red-600/20">
      <AlertTriangle className="mt-0.5 size-4 shrink-0 text-red-600" />
      <span>{message}</span>
    </div>
  );
}

export function EmptyState({ children }: { children: ReactNode }) {
  return <p className="py-6 text-center text-sm text-gray-500">{children}</p>;
}

export function Modal({
  open,
  title,
  onClose,
  children,
  wide = false,
  dirty = false,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
  dirty?: boolean;
}) {
  const dialogRef = useRef<HTMLDivElement>(null);
  const editedRef = useRef(false);

  useEffect(() => {
    if (!open) {
      editedRef.current = false;
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      if (dirty || editedRef.current) {
        if (!window.confirm("Discard what you typed and close this dialog?")) return;
      }
      onClose();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [open, dirty, onClose]);

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          key="backdrop"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.15 }}
          className="fixed inset-0 z-40 flex items-start justify-center overflow-y-auto bg-gray-950/30 p-4 pt-16"
          onMouseDown={onClose}
        >
          <motion.div
            ref={dialogRef}
            role="dialog"
            aria-label={title}
            initial={{ opacity: 0, y: 12, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 12, scale: 0.98 }}
            transition={{ duration: 0.2, ease: EASE_OUT }}
            className={cx("w-full rounded-lg border border-gray-200 bg-white shadow-lg", wide ? "max-w-2xl" : "max-w-lg")}
            onMouseDown={(event) => event.stopPropagation()}
            onInput={() => {
              editedRef.current = true;
            }}
          >
            <header className="flex items-center justify-between border-b border-gray-100 px-4 py-3">
              <h2 className="text-base font-semibold text-gray-900">{title}</h2>
              <button type="button" aria-label="Close" onClick={onClose} className="rounded-md p-1 text-gray-500 hover:bg-gray-100">
                <X className="size-4" />
              </button>
            </header>
            <div className="p-4">{children}</div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

export function Field({
  label,
  hint,
  required,
  error,
  children,
}: {
  label: string;
  hint?: string;
  required?: boolean;
  error?: string | null;
  children: ReactNode;
}) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-medium text-gray-900">
        {label}
        {required && <span className="text-rose-600"> *</span>}
      </span>
      {children}
      {error && <span className="mt-1 block text-xs text-rose-600">{error}</span>}
      {hint && !error && <span className="mt-1 block text-xs text-gray-500">{hint}</span>}
    </label>
  );
}

export function Input({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return <TremorInput className={className} inputClassName="py-1.5" {...props} />;
}

export function TextArea({ className, ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <Textarea rows={3} className={className} {...props} />;
}

export function Select({
  options,
  placeholder,
  className,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & {
  options: { value: string; label: string; disabled?: boolean }[];
  placeholder?: string;
}) {
  return (
    <SelectNative className={cx("py-1.5", className)} {...props}>
      {placeholder !== undefined && <option value="">{placeholder}</option>}
      {options.map((option) => (
        <option key={option.value} value={option.value} disabled={option.disabled}>
          {option.label}
        </option>
      ))}
    </SelectNative>
  );
}

const STAT_TONES = {
  slate: "text-gray-900",
  rose: "text-rose-600",
  amber: "text-amber-600",
  emerald: "text-emerald-600",
  indigo: "text-blue-600",
};

export function Stat({ label, value, tone = "slate", hint }: { label: string; value: ReactNode; tone?: keyof typeof STAT_TONES; hint?: string }) {
  return (
    <TremorCard className="p-4">
      <p className="text-sm text-gray-500">{label}</p>
      <p className={cx("mt-1 text-2xl font-semibold", STAT_TONES[tone])}>{value}</p>
      {hint && <p className="mt-1 text-xs text-gray-400">{hint}</p>}
    </TremorCard>
  );
}

export function Table({ headers, children }: { headers: ReactNode[]; children: ReactNode }) {
  return (
    <TableRoot className="whitespace-normal">
      <TremorTable>
        <TableHead>
          <TableRow>
            {headers.map((header, index) => (
              <TableHeaderCell key={index} className="whitespace-nowrap px-3 py-2 text-xs font-medium uppercase tracking-wide text-gray-500">
                {header}
              </TableHeaderCell>
            ))}
          </TableRow>
        </TableHead>
        <TableBody>{children}</TableBody>
      </TremorTable>
    </TableRoot>
  );
}

export function Td({ children, className }: { children: ReactNode; className?: string }) {
  return <TableCell className={cx("px-3 py-2 align-top text-gray-700", className)}>{children}</TableCell>;
}

/** Wide tables: first column stays visible while scrolling horizontally. */
export function StickyTable({ headers, children }: { headers: ReactNode[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full border-separate border-spacing-0 text-sm">
        <thead>
          <tr>
            {headers.map((header, index) => (
              <th
                key={index}
                className={cx(
                  "border-b border-gray-200 bg-gray-50 px-3 py-2 text-left text-xs font-medium uppercase tracking-wide text-gray-500",
                  index === 0 && "sticky left-0 z-10 min-w-[11rem] shadow-[1px_0_0_#e5e7eb]",
                )}
              >
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

export function StickyTd({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <td className={cx("border-b border-gray-100 bg-white px-3 py-2 align-top text-gray-700", className)}>{children}</td>
  );
}

export function StickyTdFirst({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <td
      className={cx(
        "sticky left-0 z-[1] border-b border-gray-100 bg-white px-3 py-2 align-top font-medium text-gray-900 shadow-[1px_0_0_#e5e7eb]",
        className,
      )}
    >
      {children}
    </td>
  );
}