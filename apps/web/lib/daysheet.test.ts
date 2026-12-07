import assert from "node:assert/strict";
import { test } from "node:test";

import {
  buildDaySheets,
  mondayOf,
  openSlotsByDate,
  slotWeeks,
  teamBusy,
  teamsPlayingDuring,
} from "./daysheet.ts";
import type { GameEvent, Slot } from "./types";

const NEW_YORK = "America/New_York";
const COURT = { 1: "f1", 2: "f2", 10: "f10" } as const;

function slot(id: string, court: 1 | 2 | 10, start: string, end: string, eventId: string | null = null): Slot {
  return {
    id,
    field_id: COURT[court],
    field_name: `Court ${court}`,
    start_time: start,
    end_time: end,
    is_fallback: start.includes("T22:"),
    division_id: null,
    event_id: eventId,
  };
}

function game(id: string, slotRow: Slot, home: string, away: string, status: GameEvent["status"] = "Draft"): GameEvent {
  return {
    id,
    status,
    division_id: "d1",
    division_name: "U10",
    home_team: { id: home, name: home },
    away_team: { id: away, name: away },
    slot: {
      id: slotRow.id,
      field_id: slotRow.field_id,
      field_name: slotRow.field_name,
      start_time: slotRow.start_time,
      end_time: slotRow.end_time,
    },
  };
}

// Saturday 2027-04-10, 9:00 and 11:00 local (EDT, UTC-4), plus a Tuesday 18:00 fallback slot
const sat9court10 = slot("s1", 10, "2027-04-10T13:00:00Z", "2027-04-10T15:00:00Z", "g1");
const sat9court2 = slot("s2", 2, "2027-04-10T13:00:00Z", "2027-04-10T15:00:00Z");
const sat11court1 = slot("s3", 1, "2027-04-10T15:00:00Z", "2027-04-10T17:00:00Z", "g2");
const tue6pm = slot("s4", 1, "2027-04-13T22:00:00Z", "2027-04-14T00:00:00Z");
const slots = [sat9court10, sat9court2, sat11court1, tue6pm];
const events = [game("g1", sat9court10, "Hawks", "Lions"), game("g2", sat11court1, "Owls", "Hawks", "Published")];

test("day sheets group slots by local date, start time and court", () => {
  const [saturday, tuesday] = buildDaySheets(slots, events, NEW_YORK);

  assert.equal(saturday.date, "2027-04-10");
  assert.deepEqual(saturday.courts.map((c) => c.name), ["Court 1", "Court 2", "Court 10"]);
  assert.deepEqual(saturday.rows.map((r) => r.time), ["09:00", "11:00"]);
  const [nine, eleven] = saturday.rows;
  assert.equal(nine.cells[0], null); // Court 1 has no 9:00 slot
  assert.equal(nine.cells[1]?.game, null); // Court 2 is open
  assert.equal(nine.cells[2]?.game?.home.name, "Hawks");
  assert.equal(eleven.cells[0]?.game?.status, "Published");

  assert.equal(tuesday.date, "2027-04-13");
  assert.deepEqual(tuesday.rows.map((r) => r.time), ["18:00"]);
  assert.equal(tuesday.rows[0].cells[0]?.isFallback, true);
});

test("weeks start on Monday", () => {
  assert.equal(mondayOf("2027-04-10"), "2027-04-05");
  assert.equal(mondayOf("2027-04-05"), "2027-04-05");
  assert.equal(mondayOf("2027-04-11"), "2027-04-05");
  assert.deepEqual(slotWeeks(slots, NEW_YORK), ["2027-04-05", "2027-04-12"]);
});

test("open slots are listed by date and time", () => {
  const open = openSlotsByDate(slots, NEW_YORK);
  assert.deepEqual(
    open.map((day) => [day.date, day.slots.map((s) => `${s.time} ${s.court}`)]),
    [
      ["2027-04-10", ["09:00 Court 2"]],
      ["2027-04-13", ["18:00 Court 1"]],
    ],
  );
});

test("a move is flagged when either team already plays at that time", () => {
  const busy = teamBusy(events);
  // Moving g2 (Owls vs Hawks) to Saturday 9:00 collides with Hawks' game g1
  assert.deepEqual(teamsPlayingDuring(busy, ["Owls", "Hawks"], sat9court2.start_time, sat9court2.end_time, "g2"), [
    "Hawks",
  ]);
  // A game never collides with itself
  assert.deepEqual(teamsPlayingDuring(busy, ["Hawks", "Lions"], sat9court10.start_time, sat9court10.end_time, "g1"), []);
  // Back to back is not a collision: 11:00 starts when 9:00-11:00 ends
  assert.deepEqual(teamsPlayingDuring(busy, ["Lions"], sat11court1.start_time, sat11court1.end_time, "g2"), []);
});
