// Wording and formatting for the admin screens. Pure functions.

import type { Quality, RunStatus } from "./types";

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export function plural(count: number, one: string, many = `${one}s`): string {
  return `${count} ${count === 1 ? one : many}`;
}

function joinWithAnd(items: string[]): string {
  return items.length <= 1 ? items.join("") : `${items.slice(0, -1).join(", ")} & ${items.at(-1)}`;
}

/** [5, 6] -> "Sat & Sun"; [0, 1, 2, 3, 4] -> "Mon–Fri"; [0, 2, 4] -> "Mon, Wed & Fri". */
export function formatDays(days: number[]): string {
  const sorted = [...days].sort((a, b) => a - b);
  const consecutive = sorted.every((day, i) => i === 0 || day === sorted[i - 1] + 1);
  if (sorted.length >= 3 && consecutive) {
    return `${DAY_NAMES[sorted[0]]}–${DAY_NAMES[sorted.at(-1)!]}`;
  }
  return joinWithAnd(sorted.map((d) => DAY_NAMES[d]));
}

/** "09:00" or "18:30:00" -> "9:00 AM" / "6:30 PM". */
export function formatClock(clock: string): string {
  const [hours, minutes] = clock.split(":").map(Number);
  const suffix = hours < 12 ? "AM" : "PM";
  return `${hours % 12 || 12}:${String(minutes).padStart(2, "0")} ${suffix}`;
}

export function formatGameLength(minutes: number): string {
  return minutes % 60 === 0 ? `${minutes / 60}-hour games` : `${minutes}-minute games`;
}

/** "2027-04-10" -> "Sat, Apr 10". */
export function formatDate(date: string, withYear = false): string {
  return new Intl.DateTimeFormat("en-US", {
    timeZone: "UTC",
    weekday: "short",
    month: "short",
    day: "numeric",
    ...(withYear ? { year: "numeric" } : {}),
  }).format(new Date(`${date}T12:00:00Z`));
}

export function formatDateRange(start: string, end: string | null, withYear = false): string {
  return end && end !== start
    ? `${formatDate(start, withYear)} – ${formatDate(end, withYear)}`
    : formatDate(start, withYear);
}

export function formatDuration(seconds: number): string {
  return seconds >= 60 && seconds % 60 === 0 ? plural(seconds / 60, "minute") : plural(seconds, "second");
}

/** How long something took, rounded for reading: "45 seconds", "5 minutes". */
export function formatElapsed(seconds: number): string {
  return seconds < 90 ? plural(Math.round(seconds), "second") : plural(Math.round(seconds / 60), "minute");
}

/** An instant in the organization's timezone: "Nov 21, 11:51 AM". */
export function formatInstant(instant: string, timeZone: string): string {
  return new Intl.DateTimeFormat("en-US", {
    timeZone,
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(instant));
}

const RUN_STATUS: Record<RunStatus, string> = {
  queued: "Waiting to start",
  running: "Building the schedule",
  scheduled: "Schedule built",
  precheck_failed: "Can't be scheduled as set up",
  infeasible: "No schedule fits these rules",
  timeout: "No schedule found in time",
  error: "Something went wrong",
};

export const runStatusLabel = (status: RunStatus) => RUN_STATUS[status];
export const isFinished = (status: RunStatus) => status !== "queued" && status !== "running";

/** The quality report in plain words, one line per goal. */
export function describeQuality(quality: Quality): string[] {
  return [
    quality.fallback_games === 0
      ? "No games needed fallback times"
      : `${plural(quality.fallback_games, "game")} in fallback times, ` +
        `at most ${quality.most_fallback_games_for_one_team} for any one team`,
    quality.same_day_doubles === 0
      ? "No team plays twice in one day"
      : plural(quality.same_day_doubles, "same-day doubleheader"),
    quality.back_to_backs === 0
      ? "No back-to-back days in divisions that avoid them"
      : `${plural(quality.back_to_backs, "back-to-back day")} in divisions that avoid them`,
    quality.off_pace_games === 0
      ? "Every team keeps an even pace through the season"
      : `${plural(quality.off_pace_games, "game")} off an even pace`,
    quality.proven_optimal
      ? "Proven the best possible schedule for these rules"
      : "The best found within the time limit, not proven best",
  ];
}
