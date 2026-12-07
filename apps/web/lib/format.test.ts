import assert from "node:assert/strict";
import { test } from "node:test";

import { describeQuality, formatClock, formatDate, formatDays, formatDuration, formatGameLength } from "./format.ts";

test("days, times and lengths read naturally", () => {
  assert.equal(formatDays([6, 5]), "Sat & Sun");
  assert.equal(formatDays([0, 1, 2, 3, 4]), "Mon–Fri");
  assert.equal(formatDays([0, 2, 4]), "Mon, Wed & Fri");
  assert.equal(formatDays([1]), "Tue");
  assert.equal(formatClock("09:00:00"), "9:00 AM");
  assert.equal(formatClock("18:30"), "6:30 PM");
  assert.equal(formatClock("12:00"), "12:00 PM");
  assert.equal(formatClock("00:15"), "12:15 AM");
  assert.equal(formatGameLength(120), "2-hour games");
  assert.equal(formatGameLength(90), "90-minute games");
  assert.equal(formatDate("2027-04-10"), "Sat, Apr 10");
  assert.equal(formatDuration(360), "6 minutes");
  assert.equal(formatDuration(45), "45 seconds");
});

test("the quality report is put in words", () => {
  const perfect = {
    off_pace_games: 0,
    same_day_doubles: 0,
    back_to_backs: 0,
    fallback_games: 0,
    most_fallback_games_for_one_team: 0,
    proven_optimal: true,
  };
  assert.deepEqual(describeQuality(perfect), [
    "No games needed fallback times",
    "No team plays twice in one day",
    "No back-to-back days in divisions that avoid them",
    "Every team keeps an even pace through the season",
    "Proven the best possible schedule for these rules",
  ]);

  const riverside = { ...perfect, fallback_games: 20, most_fallback_games_for_one_team: 2, off_pace_games: 1,
    proven_optimal: false };
  assert.deepEqual(describeQuality(riverside).filter((line) => !line.startsWith("No ")), [
    "20 games in fallback times, at most 2 for any one team",
    "1 game off an even pace",
    "The best found within the time limit, not proven best",
  ]);
});
