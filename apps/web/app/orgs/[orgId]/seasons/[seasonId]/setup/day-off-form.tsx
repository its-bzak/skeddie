"use client";

import { type FormEvent, startTransition, useActionState, useEffect, useRef } from "react";

import { button, errorText, input } from "@/components/styles";

import { addDayOffAction } from "./actions";

export function DayOffForm({ orgId, seasonStart, seasonEnd }: { orgId: string; seasonStart: string; seasonEnd: string }) {
  const [state, action, pending] = useActionState(addDayOffAction, { error: null, saved: false });
  const form = useRef<HTMLFormElement>(null);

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
    <form ref={form} onSubmit={submit} className="flex flex-wrap items-end gap-2 text-sm">
      <input type="hidden" name="orgId" value={orgId} />
      <label className="flex flex-col gap-1">
        From
        <input className={input} type="date" name="start_date" min={seasonStart} max={seasonEnd} required />
      </label>
      <label className="flex flex-col gap-1">
        To (optional)
        <input className={input} type="date" name="end_date" min={seasonStart} max={seasonEnd} />
      </label>
      <label className="flex flex-col gap-1">
        Reason
        <input className={input} type="text" name="reason" maxLength={255} placeholder="Memorial Day" />
      </label>
      <button className={button} disabled={pending}>
        {pending ? "Adding…" : "Add days off"}
      </button>
      {state.error && <p className={`${errorText} w-full`}>{state.error}</p>}
    </form>
  );
}
