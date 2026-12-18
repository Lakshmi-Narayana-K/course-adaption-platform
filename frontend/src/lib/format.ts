import type { Meta, UserBrief } from "../api/types";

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
  const d = new Date(value);
  const datePart = d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  const timePart = d.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit", hour12: true });
  return `${datePart}, ${timePart}`;
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const isoDateOnly = /^\d{4}-\d{2}-\d{2}$/.test(value);
  const d = isoDateOnly ? new Date(`${value}T00:00:00`) : new Date(value);
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export function formatActor(user: UserBrief | null | undefined): string {
  if (!user) return "System";
  const name = user.full_name || user.username;
  const tag = user.university_code || user.role_display;
  return tag ? `${name} (${tag})` : name;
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
