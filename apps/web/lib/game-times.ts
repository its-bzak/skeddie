// Game-time windows: the API stores one slot rule per field and weekday; the
// setup screen shows them grouped back into the windows admins think in.

import type { SlotRule } from "./types";

export type GameWindow = {
  key: string;
  days: number[]; // 0 = Monday
  fieldIds: string[];
  startTime: string;
  endTime: string;
  gameLengthMinutes: number;
  isFallback: boolean;
  divisionId: string | null;
  ruleIds: string[];
};

export function groupWindows(rules: SlotRule[]): GameWindow[] {
  const shape = (r: SlotRule) =>
    [r.start_time, r.end_time, r.game_length_minutes, r.is_fallback, r.division_id ?? ""].join("|");

  // Fields per window shape and day, then days per window shape and field set.
  const fieldsByDay = new Map<string, { rule: SlotRule; fieldIds: string[]; ruleIds: string[] }>();
  for (const rule of rules) {
    const key = `${shape(rule)}|${rule.day_of_week}`;
    const entry = fieldsByDay.get(key) ?? { rule, fieldIds: [], ruleIds: [] };
    entry.fieldIds.push(rule.field_id);
    entry.ruleIds.push(rule.id);
    fieldsByDay.set(key, entry);
  }

  const windows = new Map<string, GameWindow>();
  for (const { rule, fieldIds, ruleIds } of fieldsByDay.values()) {
    const fields = [...fieldIds].sort();
    const key = `${shape(rule)}|${fields.join(",")}`;
    const window = windows.get(key) ?? {
      key,
      days: [],
      fieldIds: fields,
      startTime: rule.start_time,
      endTime: rule.end_time,
      gameLengthMinutes: rule.game_length_minutes,
      isFallback: rule.is_fallback,
      divisionId: rule.division_id,
      ruleIds: [],
    };
    window.days.push(rule.day_of_week);
    window.ruleIds.push(...ruleIds);
    windows.set(key, window);
  }

  return [...windows.values()]
    .map((w) => ({ ...w, days: w.days.sort((a, b) => a - b) }))
    .sort(
      (a, b) =>
        Number(a.isFallback) - Number(b.isFallback) ||
        a.days[0] - b.days[0] ||
        a.startTime.localeCompare(b.startTime),
    );
}
