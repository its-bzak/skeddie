import assert from "node:assert/strict";
import { test } from "node:test";

import { groupWindows } from "./game-times.ts";
import type { SlotRule } from "./types";

let nextId = 0;

function rule(field: string, day: number, start: string, end: string, fallback = false): SlotRule {
  nextId += 1;
  return {
    id: `r${nextId}`,
    field_id: field,
    division_id: null,
    day_of_week: day,
    start_time: start,
    end_time: end,
    game_length_minutes: 120,
    is_fallback: fallback,
  };
}

test("rules are grouped back into windows, preferred first", () => {
  // Riverside: Sat & Sun 9-19 on courts 1-3, Tue & Thu 18-20 fallback on courts 1-2
  const rules = [
    ...["c1", "c2"].flatMap((court) => [1, 3].map((day) => rule(court, day, "18:00:00", "20:00:00", true))),
    ...["c1", "c2", "c3"].flatMap((court) => [5, 6].map((day) => rule(court, day, "09:00:00", "19:00:00"))),
  ];
  const [weekend, weeknights] = groupWindows(rules);

  assert.deepEqual([weekend.days, weekend.fieldIds, weekend.isFallback], [[5, 6], ["c1", "c2", "c3"], false]);
  assert.equal(weekend.ruleIds.length, 6);
  assert.deepEqual([weeknights.days, weeknights.fieldIds, weeknights.isFallback], [[1, 3], ["c1", "c2"], true]);
  assert.equal(weeknights.ruleIds.length, 4);
});

test("days with different courts stay separate windows", () => {
  const rules = [rule("c1", 5, "09:00:00", "12:00:00"), rule("c2", 5, "09:00:00", "12:00:00"),
    rule("c1", 6, "09:00:00", "12:00:00")];
  const windows = groupWindows(rules);
  assert.deepEqual(windows.map((w) => [w.days, w.fieldIds]), [
    [[5], ["c1", "c2"]],
    [[6], ["c1"]],
  ]);
});
