"use server";

// Schedule changes. Each action calls the API as the signed-in admin, which
// checks access and makes double-booking impossible.

import { refresh } from "next/cache";

import { ApiError, cancelGame, generateSlots, getRun, isId, moveGame, publishSchedule, startRun } from "@/lib/api";
import type { ScheduleRun } from "@/lib/types";

export type BuildState = { run: ScheduleRun | null; error: string | null; warnings: string[] };

/** Refresh the slots from the game times and days off, then start a run with the default time limit. */
export async function buildSchedule(_previous: BuildState, form: FormData): Promise<BuildState> {
  const orgId = String(form.get("orgId"));
  const seasonId = String(form.get("seasonId"));
  let warnings: string[] = [];
  try {
    const generation = await generateSlots(orgId, seasonId);
    warnings = [
      ...generation.stale_booked.map((slot) => `A game is outside your game times: ${slot}. Move or cancel it.`),
      ...generation.skipped,
    ];
    return { run: await startRun(orgId, seasonId), error: null, warnings };
  } catch (error) {
    // A run already in progress (perhaps started by another admin): follow that one.
    const runId = error instanceof ApiError ? error.body?.run_id : undefined;
    if (error instanceof ApiError && error.status === 409 && isId(runId)) {
      return { run: await getRun(orgId, runId), error: null, warnings };
    }
    if (error instanceof ApiError) {
      return { run: null, error: error.message, warnings };
    }
    throw error;
  }
}

export type ChangeResult = { error: string | null };

async function change(work: () => Promise<unknown>): Promise<ChangeResult> {
  try {
    await work();
  } catch (error) {
    if (error instanceof ApiError) {
      return { error: error.message };
    }
    throw error;
  }
  refresh();
  return { error: null };
}

export async function moveGameAction(orgId: string, eventId: string, slotId: string): Promise<ChangeResult> {
  return change(() => moveGame(orgId, eventId, slotId));
}

export async function cancelGameAction(orgId: string, eventId: string): Promise<ChangeResult> {
  return change(() => cancelGame(orgId, eventId));
}

export async function publishAction(form: FormData): Promise<void> {
  await publishSchedule(String(form.get("orgId")), String(form.get("seasonId")));
  refresh();
}
