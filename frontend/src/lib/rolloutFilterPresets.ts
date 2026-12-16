const STORAGE_KEY = "course-adaptation-rollout-filter-presets";

export type RolloutFilterPreset = {
  id: string;
  name: string;
  params: Record<string, string>;
};

export function loadRolloutFilterPresets(): RolloutFilterPreset[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as RolloutFilterPreset[];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function saveRolloutFilterPresets(presets: RolloutFilterPreset[]) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(presets));
}