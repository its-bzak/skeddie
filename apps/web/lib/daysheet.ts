// Day sheets: each game day as a grid of start times by courts, in the
// organization's timezone. Pure functions, so they are unit-tested directly.

import type { GameEvent, Slot, Team } from "./types";

export type SheetGame = {
  id: string;
  status: GameEvent["status"];
  divisionId: string;
  divisionName: string;
  home: Team;
  away: Team;
};

export type SheetCell = { slotId: string; isFallback: boolean; game: SheetGame | null };
export type Court = { id: string; name: string };
export type DaySheet = { date: string; courts: Court[]; rows: { time: string; cells: (SheetCell | null)[] }[] };

const formatters = new Map<string, Intl.DateTimeFormat>();

/** The local date (YYYY-MM-DD) and time (HH:MM, 24-hour) of an instant. */
export function localDateTime(instant: string, timeZone: string): { date: string; time: string } {
  let formatter = formatters.get(timeZone);
  if (!formatter) {
    formatter = new Intl.DateTimeFormat("en-CA", {
      timeZone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    });
    formatters.set(timeZone, formatter);
  }
  const part = Object.fromEntries(formatter.formatToParts(new Date(instant)).map((p) => [p.type, p.value]));
  return { date: `${part.year}-${part.month}-${part.day}`, time: `${part.hour}:${part.minute}` };
}

export function addDays(date: string, days: number): string {
  const day = new Date(`${date}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() + days);
  return day.toISOString().slice(0, 10);
}

/** The Monday of the Monday-Sunday week a date falls in. */
export function mondayOf(date: string): string {
  const weekday = (new Date(`${date}T00:00:00Z`).getUTCDay() + 6) % 7;
  return addDays(date, -weekday);
}

/** "Court 2" before "Court 10". */
export const naturalCompare = (a: string, b: string) => a.localeCompare(b, "en", { numeric: true });

export function sheetGame(event: GameEvent): SheetGame {
  return {
    id: event.id,
    status: event.status,
    divisionId: event.division_id,
    divisionName: event.division_name,
    home: event.home_team,
    away: event.away_team,
  };
}

export function buildDaySheets(slots: Slot[], events: GameEvent[], timeZone: string): DaySheet[] {
  const gameBySlot = new Map(
    events.filter((e) => e.slot && e.status !== "Cancelled").map((e) => [e.slot!.id, sheetGame(e)]),
  );
  const byDate = new Map<string, { slot: Slot; time: string }[]>();
  for (const slot of slots) {
    const { date, time } = localDateTime(slot.start_time, timeZone);
    byDate.set(date, [...(byDate.get(date) ?? []), { slot, time }]);
  }

  return [...byDate.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([date, entries]) => {
      const courts = [...new Map(entries.map(({ slot }) => [slot.field_id, slot.field_name])).entries()]
        .map(([id, name]) => ({ id, name }))
        .sort((a, b) => naturalCompare(a.name, b.name));
      const times = [...new Set(entries.map((e) => e.time))].sort();
      const at = new Map(entries.map(({ slot, time }) => [`${time}|${slot.field_id}`, slot]));
      const rows = times.map((time) => ({
        time,
        cells: courts.map((court) => {
          const slot = at.get(`${time}|${court.id}`);
          return slot ? { slotId: slot.id, isFallback: slot.is_fallback, game: gameBySlot.get(slot.id) ?? null } : null;
        }),
      }));
      return { date, courts, rows };
    });
}

/** Mondays of the weeks that have at least one slot, in order. */
export function slotWeeks(slots: Slot[], timeZone: string): string[] {
  return [...new Set(slots.map((s) => mondayOf(localDateTime(s.start_time, timeZone).date)))].sort();
}

export type OpenSlot = { id: string; time: string; court: string; isFallback: boolean; start: string; end: string };

/** Free slots grouped by local date, for moving a game. */
export function openSlotsByDate(slots: Slot[], timeZone: string): { date: string; slots: OpenSlot[] }[] {
  const byDate = new Map<string, OpenSlot[]>();
  for (const slot of slots) {
    if (slot.event_id !== null) {
      continue;
    }
    const { date, time } = localDateTime(slot.start_time, timeZone);
    const open = {
      id: slot.id,
      time,
      court: slot.field_name,
      isFallback: slot.is_fallback,
      start: slot.start_time,
      end: slot.end_time,
    };
    byDate.set(date, [...(byDate.get(date) ?? []), open]);
  }
  return [...byDate.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([date, open]) => ({
      date,
      slots: open.sort((a, b) => a.time.localeCompare(b.time) || naturalCompare(a.court, b.court)),
    }));
}

export type Busy = Record<string, { gameId: string; start: string; end: string }[]>;

/** Every scheduled game of each team, to warn before a move that would double-book one. */
export function teamBusy(events: GameEvent[]): Busy {
  const busy: Busy = {};
  for (const event of events) {
    if (!event.slot || event.status === "Cancelled") {
      continue;
    }
    for (const team of [event.home_team, event.away_team]) {
      (busy[team.id] ??= []).push({ gameId: event.id, start: event.slot.start_time, end: event.slot.end_time });
    }
  }
  return busy;
}

/** Ids of the teams (of those given) that already play during [start, end), ignoring one game. */
export function teamsPlayingDuring(
  busy: Busy,
  teamIds: string[],
  start: string,
  end: string,
  ignoreGameId: string,
): string[] {
  const from = Date.parse(start);
  const to = Date.parse(end);
  return teamIds.filter((teamId) =>
    (busy[teamId] ?? []).some(
      (game) => game.gameId !== ignoreGameId && Date.parse(game.start) < to && from < Date.parse(game.end),
    ),
  );
}
