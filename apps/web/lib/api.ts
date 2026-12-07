import "server-only";

import { notFound, redirect } from "next/navigation";
import { cache } from "react";

import { sessionToken } from "./session";
import type {
  DayOff,
  Division,
  GameEvent,
  Me,
  ScheduleRun,
  Season,
  Setup,
  Slot,
  SlotGeneration,
  SlotRule,
} from "./types";

const API_URL = process.env.SKEDDIE_API_URL ?? "http://127.0.0.1:8000";
const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** A refusal from the API, carrying its readable explanation. */
export class ApiError extends Error {
  readonly status: number;
  readonly body: Record<string, unknown> | null;

  constructor(status: number, message: string, body: Record<string, unknown> | null) {
    super(message);
    this.status = status;
    this.body = body;
  }
}

/** Ids from the URL or a form go into API paths, so only well-formed ones are allowed. */
export function isId(value: unknown): value is string {
  return typeof value === "string" && ID.test(value);
}

export function requireId(value: unknown): string {
  if (!isId(value)) {
    notFound();
  }
  return value;
}

/** The API's own words: FastAPI sends `detail` as text, or as a list of validation errors. */
function explain(body: Record<string, unknown> | null, status: number): string {
  const detail = body?.detail;
  let message =
    typeof detail === "string"
      ? detail
      : Array.isArray(detail)
        ? detail.map((d) => String(d?.msg ?? d).replace(/^Value error, /, "")).join(" ")
        : `The request failed (HTTP ${status}).`;
  if (Array.isArray(body?.problems)) {
    message += `: ${body.problems.join("; ")}`;
  }
  return message;
}

type ApiRequest = { method?: string; body?: unknown; token?: string };

/** Call the API as the signed-in admin and return the raw response. */
export async function apiResponse(path: string, request: ApiRequest = {}): Promise<Response> {
  const token = request.token ?? (await sessionToken());
  if (!token) {
    return Response.json({ detail: "Sign in required" }, { status: 401 });
  }
  return fetch(`${API_URL}${path}`, {
    method: request.method ?? "GET",
    headers: {
      Authorization: `Bearer ${token}`,
      ...(request.body === undefined ? {} : { "Content-Type": "application/json" }),
    },
    body: request.body === undefined ? undefined : JSON.stringify(request.body),
    cache: "no-store",
  });
}

/** Call the API and parse the result; a missing or expired sign-in goes to the sign-in page. */
async function apiFetch<T>(path: string, request: ApiRequest = {}): Promise<T> {
  const response = await apiResponse(path, request);
  if (response.status === 401) {
    redirect("/sign-in");
  }
  if (response.status === 204) {
    return undefined as T;
  }
  const body = (await response.json().catch(() => null)) as Record<string, unknown> | null;
  if (!response.ok) {
    throw new ApiError(response.status, explain(body, response.status), body);
  }
  return body as T;
}

/** For pages: anything the admin can't reach is simply not found. */
async function read<T>(path: string): Promise<T> {
  try {
    return await apiFetch<T>(path);
  } catch (error) {
    if (error instanceof ApiError && (error.status === 403 || error.status === 404)) {
      notFound();
    }
    throw error;
  }
}

const orgPath = (orgId: string) => `/orgs/${requireId(orgId)}`;
const seasonPath = (orgId: string, seasonId: string) => `${orgPath(orgId)}/seasons/${requireId(seasonId)}`;

// Reads, deduplicated within one request
export const getMe = cache(() => read<Me>("/me"));
export const getSeasons = cache((orgId: string) => read<Season[]>(`${orgPath(orgId)}/seasons`));
export const getSetup = cache((orgId: string, seasonId: string) => read<Setup>(`${seasonPath(orgId, seasonId)}/setup`));
export const getSlots = (orgId: string, seasonId: string) => read<Slot[]>(`${seasonPath(orgId, seasonId)}/slots`);
export const getEvents = (orgId: string, seasonId: string) =>
  read<GameEvent[]>(`${seasonPath(orgId, seasonId)}/events`);
export const getRuns = (orgId: string, seasonId: string) =>
  read<ScheduleRun[]>(`${seasonPath(orgId, seasonId)}/schedule-runs`);
export const getRun = (orgId: string, runId: string) =>
  apiFetch<ScheduleRun>(`${orgPath(orgId)}/schedule-runs/${requireId(runId)}`);

// Changes (for server actions)
export type DivisionRules = {
  meetings_per_opponent: number | null;
  games_per_team: number | null;
  max_games_per_week: number | null;
  allow_back_to_back_days: boolean;
};

export type GameTimes = {
  field_ids: string[];
  days_of_week: number[];
  start_time: string;
  end_time: string;
  game_length_minutes: number;
  is_fallback: boolean;
  division_id: string | null;
};

export const setDivisionRules = (orgId: string, divisionId: string, rules: DivisionRules) =>
  apiFetch<Division>(`${orgPath(orgId)}/divisions/${requireId(divisionId)}/rules`, { method: "PUT", body: rules });
export const addGameTimes = (orgId: string, seasonId: string, times: GameTimes) =>
  apiFetch<SlotRule[]>(`${seasonPath(orgId, seasonId)}/slot-rules`, { method: "POST", body: times });
export const deleteGameTimes = (orgId: string, ruleId: string) =>
  apiFetch<void>(`${orgPath(orgId)}/slot-rules/${requireId(ruleId)}`, { method: "DELETE" });
export const addDayOff = (orgId: string, dayOff: { start_date: string; end_date: string | null; reason: string | null }) =>
  apiFetch<DayOff>(`${orgPath(orgId)}/days-off`, { method: "POST", body: dayOff });
export const deleteDayOff = (orgId: string, dayOffId: string) =>
  apiFetch<void>(`${orgPath(orgId)}/days-off/${requireId(dayOffId)}`, { method: "DELETE" });
export const generateSlots = (orgId: string, seasonId: string) =>
  apiFetch<SlotGeneration>(`${seasonPath(orgId, seasonId)}/slots/generate`, { method: "POST" });
export const startRun = (orgId: string, seasonId: string) =>
  apiFetch<ScheduleRun>(`${seasonPath(orgId, seasonId)}/schedule-runs`, { method: "POST" });
export const moveGame = (orgId: string, eventId: string, slotId: string) =>
  apiFetch<GameEvent>(`${orgPath(orgId)}/events/${requireId(eventId)}`, {
    method: "PATCH",
    body: { time_slot_id: requireId(slotId) },
  });
export const cancelGame = (orgId: string, eventId: string) =>
  apiFetch<GameEvent>(`${orgPath(orgId)}/events/${requireId(eventId)}`, {
    method: "PATCH",
    body: { status: "Cancelled" },
  });
export const publishSchedule = (orgId: string, seasonId: string) =>
  apiFetch<{ published: number }>(`${seasonPath(orgId, seasonId)}/publish`, { method: "POST" });
