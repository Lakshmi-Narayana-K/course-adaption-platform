import type { ContentStage, Meta } from "../api/types";
import { labelFor } from "./format";

/** One label source for rollout status everywhere (API enums via /meta/). */
export function rolloutStatusLabel(meta: Meta | null, status: string, stage?: ContentStage | "" | null): string {
  if (status === "with_content_team" && stage) {
    return `With content team · ${labelFor(meta, "ContentStage", stage)}`;
  }
  return labelFor(meta, "RolloutStatus", status);
}