"use client";

import { useActionState, useState } from "react";

import { button, card, errorText, input, muted, successText } from "@/components/styles";
import { plural } from "@/lib/format";
import type { Division } from "@/lib/types";

import { saveDivisionRules } from "./actions";

const WEEKLY_CAPS = [1, 2, 3, 4];

export function DivisionForm({ orgId, division }: { orgId: string; division: Division }) {
  const [state, action, pending] = useActionState(saveDivisionRules, { error: null, saved: false });
  const [mode, setMode] = useState(division.games_per_team !== null ? "games" : "meetings");
  const [count, setCount] = useState(division.games_per_team ?? division.meetings_per_opponent ?? 2);
  const teams = division.teams.length;
  const gamesPerTeam = mode === "meetings" ? count * (teams - 1) : count;

  return (
    <form action={action} className={`${card} flex flex-col gap-3`}>
      <input type="hidden" name="orgId" value={orgId} />
      <input type="hidden" name="divisionId" value={division.id} />
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="font-semibold">{division.name}</h3>
        <span className={muted}>{plural(teams, "team")}</span>
      </div>

      <div className="flex flex-wrap items-center gap-2 text-sm">
        <select className={input} name="mode" value={mode} onChange={(e) => setMode(e.target.value)}>
          <option value="meetings">Times each pair of teams meets</option>
          <option value="games">Games each team plays</option>
        </select>
        <input
          className={`${input} w-20`}
          type="number"
          name="count"
          min={1}
          max={mode === "meetings" ? 10 : 200}
          value={count}
          onChange={(e) => setCount(Number(e.target.value))}
          required
        />
      </div>
      {gamesPerTeam > 0 && <p className={muted}>Each team plays {plural(gamesPerTeam, "game")}.</p>}

      <label className="flex items-center gap-2 text-sm">
        Most games per team in a week
        <select className={input} name="max_games_per_week" defaultValue={division.max_games_per_week ?? ""}>
          <option value="">No limit</option>
          {WEEKLY_CAPS.map((cap) => (
            <option key={cap} value={cap}>
              {cap}
            </option>
          ))}
        </select>
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" name="allow_back_to_back_days" defaultChecked={division.allow_back_to_back_days} />
        Games on back-to-back days are fine (for example Saturday and Sunday)
      </label>

      <div className="flex items-center gap-3">
        <button className={button} disabled={pending}>
          {pending ? "Saving…" : "Save"}
        </button>
        {state.error && <p className={errorText}>{state.error}</p>}
        {state.saved && !pending && <p className={successText}>Saved</p>}
      </div>
    </form>
  );
}
