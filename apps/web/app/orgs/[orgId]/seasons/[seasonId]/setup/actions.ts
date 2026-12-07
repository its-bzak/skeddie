"use server";

// Setup changes. Each action calls the API as the signed-in admin; the API
// checks that they administer the organization and validates every value.

import { refresh } from "next/cache";

import { addDayOff, addGameTimes, ApiError, deleteDayOff, deleteGameTimes, setDivisionRules } from "@/lib/api";

export type FormState = { error: string | null; saved: boolean };

const text = (form: FormData, name: string) => String(form.get(name) ?? "").trim();

function refused(error: unknown): FormState {
  if (error instanceof ApiError) {
    return { error: error.message, saved: false };
  }
  throw error;
}

export async function saveDivisionRules(_previous: FormState, form: FormData): Promise<FormState> {
  const count = Number(text(form, "count"));
  const cap = text(form, "max_games_per_week");
  try {
    await setDivisionRules(text(form, "orgId"), text(form, "divisionId"), {
      meetings_per_opponent: text(form, "mode") === "meetings" ? count : null,
      games_per_team: text(form, "mode") === "games" ? count : null,
      max_games_per_week: cap === "" ? null : Number(cap),
      allow_back_to_back_days: form.get("allow_back_to_back_days") === "on",
    });
  } catch (error) {
    return refused(error);
  }
  refresh();
  return { error: null, saved: true };
}

export async function addGameTimesAction(_previous: FormState, form: FormData): Promise<FormState> {
  const fieldIds = form.getAll("field").map(String);
  const days = form.getAll("day").map(Number);
  if (fieldIds.length === 0) {
    return { error: "Choose at least one court.", saved: false };
  }
  if (days.length === 0) {
    return { error: "Choose at least one day.", saved: false };
  }
  try {
    await addGameTimes(text(form, "orgId"), text(form, "seasonId"), {
      field_ids: fieldIds,
      days_of_week: days,
      start_time: text(form, "start_time"),
      end_time: text(form, "end_time"),
      game_length_minutes: Number(text(form, "game_length_minutes")),
      is_fallback: text(form, "kind") === "fallback",
      division_id: text(form, "division_id") || null,
    });
  } catch (error) {
    return refused(error);
  }
  refresh();
  return { error: null, saved: true };
}

/** Removes a whole window: one rule per court and day. */
export async function deleteGameTimesAction(form: FormData): Promise<void> {
  const orgId = text(form, "orgId");
  for (const ruleId of form.getAll("rule")) {
    await deleteGameTimes(orgId, String(ruleId));
  }
  refresh();
}

export async function addDayOffAction(_previous: FormState, form: FormData): Promise<FormState> {
  try {
    await addDayOff(text(form, "orgId"), {
      start_date: text(form, "start_date"),
      end_date: text(form, "end_date") || null,
      reason: text(form, "reason") || null,
    });
  } catch (error) {
    return refused(error);
  }
  refresh();
  return { error: null, saved: true };
}

export async function deleteDayOffAction(form: FormData): Promise<void> {
  await deleteDayOff(text(form, "orgId"), text(form, "dayOffId"));
  refresh();
}
