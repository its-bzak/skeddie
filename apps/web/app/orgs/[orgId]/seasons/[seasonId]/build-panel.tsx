"use client";

import { useRouter } from "next/navigation";
import { useActionState, useEffect, useState } from "react";

import { button, card, errorText, muted } from "@/components/styles";
import { formatDuration, isFinished, runStatusLabel } from "@/lib/format";
import type { ScheduleRun } from "@/lib/types";

import { buildSchedule } from "./actions";

const POLL_MILLISECONDS = 2000;

export function BuildPanel({
  orgId,
  seasonId,
  activeRun,
  defaultLimitSeconds,
}: {
  orgId: string;
  seasonId: string;
  activeRun: ScheduleRun | null;
  defaultLimitSeconds: number;
}) {
  const [state, action, pending] = useActionState(buildSchedule, { run: null, error: null, warnings: [] });
  const [finishedRunId, setFinishedRunId] = useState<string | null>(null);
  const run = state.run ?? activeRun;
  const inProgress = run !== null && !isFinished(run.status) && run.id !== finishedRunId;

  return (
    <div className={`${card} flex flex-col gap-3`}>
      <form action={action} className="flex flex-wrap items-center gap-3">
        <input type="hidden" name="orgId" value={orgId} />
        <input type="hidden" name="seasonId" value={seasonId} />
        <button className={button} disabled={pending || inProgress}>
          {pending ? "Starting…" : inProgress ? "Building…" : "Build schedule"}
        </button>
        <p className={muted}>
          Replaces the draft games and keeps published ones. Takes up to {formatDuration(defaultLimitSeconds)}, and
          stops early once the schedule is proven best.
        </p>
      </form>
      {inProgress && <RunProgress key={run.id} orgId={orgId} initialRun={run} onFinished={setFinishedRunId} />}
      {state.error && <p className={errorText}>{state.error}</p>}
      {state.warnings.length > 0 && (
        <ul className="list-disc pl-5 text-sm text-amber-800 dark:text-amber-300">
          {state.warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

function RunProgress({
  orgId,
  initialRun,
  onFinished,
}: {
  orgId: string;
  initialRun: ScheduleRun;
  onFinished: (runId: string) => void;
}) {
  const router = useRouter();
  const [run, setRun] = useState(initialRun);
  const [now, setNow] = useState<number | null>(null);
  const [lost, setLost] = useState(false);

  useEffect(() => {
    const timer = setInterval(async () => {
      setNow(Date.now());
      const response = await fetch(`/api/runs/${orgId}/${initialRun.id}`, { cache: "no-store" }).catch(() => null);
      if (!response?.ok) {
        setLost(true);
        return;
      }
      const latest: ScheduleRun = await response.json();
      setLost(false);
      setRun(latest);
      if (isFinished(latest.status)) {
        clearInterval(timer);
        onFinished(latest.id);
        router.refresh();
      }
    }, POLL_MILLISECONDS);
    return () => clearInterval(timer);
  }, [orgId, initialRun.id, onFinished, router]);

  const startedAt = Date.parse(run.started_at ?? run.created_at);
  const elapsedSeconds = now === null ? 0 : Math.max(0, Math.round((now - startedAt) / 1000));
  const share = Math.min(100, (elapsedSeconds / run.time_limit_seconds) * 100);

  return (
    <div className="flex flex-col gap-1" aria-live="polite">
      <p className="text-sm font-medium">
        {runStatusLabel(run.status)}… {clock(elapsedSeconds)} of up to {clock(run.time_limit_seconds)}
      </p>
      <div className="h-2 w-full overflow-hidden rounded bg-zinc-200 dark:bg-zinc-800">
        <div className="h-full bg-zinc-900 transition-all dark:bg-zinc-100" style={{ width: `${share}%` }} />
      </div>
      {lost && <p className={errorText}>Lost contact with the server; still trying.</p>}
    </div>
  );
}

const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
