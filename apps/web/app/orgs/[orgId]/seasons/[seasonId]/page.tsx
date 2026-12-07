import Form from "next/form";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { card, errorText, input, muted, secondaryButton } from "@/components/styles";
import { getEvents, getMe, getRuns, getSetup, getSlots } from "@/lib/api";
import {
  addDays,
  buildDaySheets,
  localDateTime,
  mondayOf,
  openSlotsByDate,
  slotWeeks,
  teamBusy,
} from "@/lib/daysheet";
import {
  describeQuality,
  formatDate,
  formatElapsed,
  formatInstant,
  isFinished,
  plural,
  runStatusLabel,
} from "@/lib/format";
import type { ScheduleRun } from "@/lib/types";

import { BuildPanel } from "./build-panel";
import { PublishButton } from "./publish-button";
import { ScheduleBoard } from "./schedule-board";

type SeasonParams = Promise<{ orgId: string; seasonId: string }>;
type Query = Promise<Record<string, string | string[] | undefined>>;

export default function SchedulePage({ params, searchParams }: PageProps<"/orgs/[orgId]/seasons/[seasonId]">) {
  return (
    <Suspense fallback={<p className={muted}>Loading the schedule…</p>}>
      <Schedule params={params} searchParams={searchParams} />
    </Suspense>
  );
}

const first = (value: string | string[] | undefined) => (Array.isArray(value) ? value[0] : value) || null;

async function Schedule({ params, searchParams }: { params: SeasonParams; searchParams: Query }) {
  const { orgId, seasonId } = await params;
  const query = await searchParams;
  const [me, setup, runs, events, slots] = await Promise.all([
    getMe(),
    getSetup(orgId, seasonId),
    getRuns(orgId, seasonId),
    getEvents(orgId, seasonId),
    getSlots(orgId, seasonId),
  ]);
  const organization = me.organizations.find((o) => o.id === orgId);
  if (!organization) {
    notFound();
  }
  const timeZone = organization.timezone;
  const latest = runs[0] ?? null;

  const scheduled = events.filter((e) => e.slot && e.status !== "Cancelled");
  const drafts = scheduled.filter((e) => e.status === "Draft").length;
  const cancelled = events.filter((e) => e.status === "Cancelled").length;
  const unscheduled = events.filter((e) => !e.slot && e.status !== "Cancelled").length;

  // One week at a time; by default the first week with a game.
  const weeks = slotWeeks(slots, timeZone);
  const requested = first(query.week);
  const firstGameWeek = scheduled[0] && mondayOf(localDateTime(scheduled[0].slot!.start_time, timeZone).date);
  const week = requested && weeks.includes(requested) ? requested : (firstGameWeek ?? weeks[0] ?? null);
  const weekIndex = week ? weeks.indexOf(week) : -1;
  const inWeek = (instant: string) => {
    const date = localDateTime(instant, timeZone).date;
    return week !== null && date >= week && date <= addDays(week, 6);
  };
  const days = buildDaySheets(slots.filter((s) => inWeek(s.start_time)), events, timeZone);

  const divisionId = first(query.division);
  const teamId = first(query.team);
  const weekLink = (target: string) => {
    const search = new URLSearchParams({ week: target });
    if (divisionId) search.set("division", divisionId);
    if (teamId) search.set("team", teamId);
    return `?${search}`;
  };

  return (
    <div className="flex flex-col gap-6">
      <BuildPanel
        orgId={orgId}
        seasonId={seasonId}
        activeRun={latest && !isFinished(latest.status) ? latest : null}
        defaultLimitSeconds={setup.default_time_limit_seconds}
      />
      {latest && isFinished(latest.status) && <RunSummary run={latest} timeZone={timeZone} />}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className={muted}>
          {plural(scheduled.length, "game")} scheduled ({drafts} draft, {scheduled.length - drafts} published)
          {unscheduled > 0 && ` · ${unscheduled} without a time`}
          {cancelled > 0 && ` · ${cancelled} cancelled`}
        </p>
        {drafts > 0 && <PublishButton orgId={orgId} seasonId={seasonId} drafts={drafts} />}
      </div>

      {week === null ? (
        <p className={muted}>No game slots yet. Set game times on the Setup tab, then build the schedule.</p>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <nav className="flex items-center gap-2 text-sm" aria-label="Weeks">
              {weekIndex > 0 ? (
                <Link className={secondaryButton} href={weekLink(weeks[weekIndex - 1])}>
                  ← Previous
                </Link>
              ) : (
                <span className={`${secondaryButton} opacity-40`}>← Previous</span>
              )}
              <span className="font-medium">
                Week of {formatDate(week)} ({weekIndex + 1} of {weeks.length})
              </span>
              {weekIndex < weeks.length - 1 ? (
                <Link className={secondaryButton} href={weekLink(weeks[weekIndex + 1])}>
                  Next →
                </Link>
              ) : (
                <span className={`${secondaryButton} opacity-40`}>Next →</span>
              )}
            </nav>
            <Form action={`/orgs/${orgId}/seasons/${seasonId}`} className="flex flex-wrap items-center gap-2 text-sm">
              <input type="hidden" name="week" value={week} />
              <select className={input} name="division" defaultValue={divisionId ?? ""} aria-label="Division">
                <option value="">All divisions</option>
                {setup.divisions.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </select>
              <select className={input} name="team" defaultValue={teamId ?? ""} aria-label="Team">
                <option value="">All teams</option>
                {setup.divisions.flatMap((d) =>
                  d.teams.map((t) => (
                    <option key={t.id} value={t.id}>
                      {d.name} {t.name}
                    </option>
                  )),
                )}
              </select>
              <button className={secondaryButton}>Highlight</button>
            </Form>
          </div>
          <p className={muted}>
            Dashed: draft · Solid: published · Amber: fallback time. Click a game to move or cancel it.
          </p>
          <ScheduleBoard
            orgId={orgId}
            days={days}
            openSlots={openSlotsByDate(slots, timeZone)}
            busy={teamBusy(events)}
            filter={{ divisionId, teamId }}
          />
        </>
      )}
    </div>
  );
}

function RunSummary({ run, timeZone }: { run: ScheduleRun; timeZone: string }) {
  return (
    <div className={`${card} flex flex-col gap-2`}>
      <p className="font-medium">
        {runStatusLabel(run.status)}{" "}
        <span className="font-normal text-zinc-600 dark:text-zinc-400">
          · {formatInstant(run.finished_at ?? run.created_at, timeZone)}
          {run.status === "scheduled" && ` · ${plural(run.games_scheduled, "game")}`}
          {run.solve_seconds !== null && ` · took ${formatElapsed(run.solve_seconds)}`}
        </span>
      </p>
      {run.quality && (
        <ul className="list-disc pl-5 text-sm">
          {describeQuality(run.quality).map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      )}
      {run.issues.length > 0 && (
        <ul className="list-disc pl-5 text-sm text-amber-800 dark:text-amber-300">
          {run.issues.map((issue) => (
            <li key={issue}>{issue}</li>
          ))}
        </ul>
      )}
      {run.error && <p className={errorText}>{run.error}</p>}
    </div>
  );
}
