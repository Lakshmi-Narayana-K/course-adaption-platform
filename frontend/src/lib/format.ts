import type { Meta, Role } from "../api/types";

export function labelFor(meta: Meta | null, enumName: string, value: string | null | undefined): string {
  if (!value) return "—";
  const match = meta?.enums[enumName]?.find((choice) => choice.value === value);
  return match?.label ?? humanize(value);
}

export function humanize(value: string): string {
  return value.replace(/_/g, " ").replace(/\b\w/g, (char) => char.toUpperCase());
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  return new Date(value).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  return new Date(value).toLocaleDateString("en-IN", { dateStyle: "medium" });
}

export function formatDuration(totalSeconds: number | null | undefined): string {
  if (totalSeconds === null || totalSeconds === undefined) return "—";
  const negative = totalSeconds < 0;
  let seconds = Math.abs(totalSeconds);
  const days = Math.floor(seconds / 86400);
  seconds -= days * 86400;
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds - hours * 3600) / 60);
  const parts = days ? [`${days}d`, `${hours}h`] : hours ? [`${hours}h`, `${minutes}m`] : [`${minutes}m`];
  return `${negative ? "-" : ""}${parts.join(" ")}`;
}

export function timeSince(value: string, now: Date = new Date()): string {
  return formatDuration(Math.floor((now.getTime() - new Date(value).getTime()) / 1000));
}

export const INTERNAL_ROLES: Role[] = ["csi_coordinator", "content", "team_member", "leadership"];

export const isCsi = (role: Role) => role === "csi_coordinator";
export const isInternal = (role: Role) => INTERNAL_ROLES.includes(role);
export const canManageCourses = (role: Role) => role === "csi_coordinator" || role === "content";
