"use client";

import { type FormEvent, startTransition, useActionState, useEffect, useRef } from "react";

import { button, card, errorText, input, muted } from "@/components/styles";
import type { Division, Field } from "@/lib/types";

import { addGameTimesAction } from "./actions";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const GAME_LENGTHS = [30, 45, 60, 75, 90, 105, 120, 150, 180];

export function GameTimesForm({
  orgId,
  seasonId,
  fields,
  divisions,
}: {
  orgId: string;
  seasonId: string;
  fields: Field[];
  divisions: Division[];
}) {
  const [state, action, pending] = useActionState(addGameTimesAction, { error: null, saved: false });
  const form = useRef<HTMLFormElement>(null);

  // Keep what was typed when the API refuses it; clear the form once it's added.
  useEffect(() => {
    if (state.saved) {
      form.current?.reset();
    }
  }, [state]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => action(data));
  }

  return (
    <form ref={form} onSubmit={submit} className={`${card} flex flex-col gap-3`}>
      <h3 className="font-semibold">Add game times</h3>
      <input type="hidden" name="orgId" value={orgId} />
      <input type="hidden" name="seasonId" value={seasonId} />

      <fieldset className="flex flex-wrap items-center gap-3 text-sm">
        <legend className="mb-1 font-medium">Days</legend>
        {DAYS.map((day, index) => (
          <label key={day} className="flex items-center gap-1">
            <input type="checkbox" name="day" value={index} /> {day}
          </label>
        ))}
      </fieldset>

      <div className="flex flex-wrap items-center gap-2 text-sm">
        <label className="flex items-center gap-2">
          From <input className={input} type="time" name="start_time" defaultValue="09:00" required />
        </label>
        <label className="flex items-center gap-2">
          to <input className={input} type="time" name="end_time" defaultValue="17:00" required />
        </label>
        <label className="flex items-center gap-2">
          Game length
          <select className={input} name="game_length_minutes" defaultValue={120}>
            {GAME_LENGTHS.map((minutes) => (
              <option key={minutes} value={minutes}>
                {minutes} minutes
              </option>
            ))}
          </select>
        </label>
      </div>

      <fieldset className="flex flex-wrap items-center gap-3 text-sm">
        <legend className="mb-1 font-medium">Courts</legend>
        {fields.map((field) => (
          <label key={field.id} className="flex items-center gap-1">
            <input type="checkbox" name="field" value={field.id} defaultChecked /> {field.name}
          </label>
        ))}
      </fieldset>

      <fieldset className="flex flex-col gap-1 text-sm">
        <legend className="mb-1 font-medium">Kind</legend>
        <label className="flex items-center gap-2">
          <input type="radio" name="kind" value="preferred" defaultChecked /> Preferred
        </label>
        <label className="flex items-center gap-2">
          <input type="radio" name="kind" value="fallback" /> Fallback{" "}
          <span className={muted}>(used only when preferred times run out, spread fairly across teams)</span>
        </label>
      </fieldset>

      <label className="flex items-center gap-2 text-sm">
        For
        <select className={input} name="division_id" defaultValue="">
          <option value="">All divisions</option>
          {divisions.map((division) => (
            <option key={division.id} value={division.id}>
              {division.name} only
            </option>
          ))}
        </select>
      </label>

      <div className="flex items-center gap-3">
        <button className={button} disabled={pending}>
          {pending ? "Adding…" : "Add game times"}
        </button>
        {state.error && <p className={errorText}>{state.error}</p>}
      </div>
    </form>
  );
}
