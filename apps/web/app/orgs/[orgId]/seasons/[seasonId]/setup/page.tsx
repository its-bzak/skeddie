import { type ReactNode, Suspense } from "react";

import { ConfirmSubmit } from "@/components/confirm-submit";
import { card, dangerButton, muted } from "@/components/styles";
import { getSetup } from "@/lib/api";
import { naturalCompare } from "@/lib/daysheet";
import { formatClock, formatDateRange, formatDays, formatGameLength, plural } from "@/lib/format";
import { groupWindows } from "@/lib/game-times";

import { deleteDayOffAction, deleteGameTimesAction } from "./actions";
import { DayOffForm } from "./day-off-form";
import { DivisionForm } from "./division-form";
import { GameTimesForm } from "./game-times-form";

type SeasonParams = Promise<{ orgId: string; seasonId: string }>;

export default function SetupPage({ params }: PageProps<"/orgs/[orgId]/seasons/[seasonId]/setup">) {
  return (
    <Suspense fallback={<p className={muted}>Loading setup…</p>}>
      <SetupScreen params={params} />
    </Suspense>
  );
}

function Section({ title, description, children }: { title: string; description: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-3">
      <div>
        <h2 className="text-lg font-semibold">{title}</h2>
        <p className={muted}>{description}</p>
      </div>
      {children}
    </section>
  );
}

async function SetupScreen({ params }: { params: SeasonParams }) {
  const { orgId, seasonId } = await params;
  const setup = await getSetup(orgId, seasonId);
  const fieldName = new Map(setup.fields.map((f) => [f.id, f.name]));
  const divisionName = new Map(setup.divisions.map((d) => [d.id, d.name]));
  const windows = groupWindows(setup.slot_rules);

  return (
    <div className="flex flex-col gap-8">
      <p className={muted}>
        {plural(setup.planned_games, "game")} planned ·{" "}
        {setup.slots === 0
          ? "game slots are created from these game times when you build the schedule"
          : `${plural(setup.slots, "game slot")} (${setup.fallback_slots} in fallback times) as of the last build`}
      </p>

      <Section title="Divisions" description="How often teams play, how many games a week they can handle, and rest.">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {setup.divisions.map((division) => (
            <DivisionForm key={division.id} orgId={orgId} division={division} />
          ))}
        </div>
      </Section>

      <Section
        title="Game times"
        description="Weekly windows when games can be played. Preferred times are filled first; fallback times only when needed."
      >
        {windows.length === 0 ? (
          <p className={muted}>No game times yet.</p>
        ) : (
          <ul className={`${card} flex flex-col divide-y divide-zinc-200 p-0 dark:divide-zinc-800`}>
            {windows.map((window) => (
              <li key={window.key} className="flex flex-wrap items-center justify-between gap-2 px-4 py-2 text-sm">
                <span>
                  <span className="font-medium">{formatDays(window.days)}</span> ·{" "}
                  {formatClock(window.startTime)}–{formatClock(window.endTime)} ·{" "}
                  {formatGameLength(window.gameLengthMinutes)} ·{" "}
                  {window.fieldIds.map((id) => fieldName.get(id) ?? "Unknown court").sort(naturalCompare).join(", ")}{" "}
                  · {window.divisionId ? `${divisionName.get(window.divisionId)} only` : "All divisions"}{" "}
                  <span
                    className={
                      "ml-1 rounded px-1.5 py-0.5 text-xs font-medium " +
                      (window.isFallback
                        ? "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-200"
                        : "bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200")
                    }
                  >
                    {window.isFallback ? "Fallback" : "Preferred"}
                  </span>
                </span>
                <form action={deleteGameTimesAction}>
                  <input type="hidden" name="orgId" value={orgId} />
                  {window.ruleIds.map((ruleId) => (
                    <input key={ruleId} type="hidden" name="rule" value={ruleId} />
                  ))}
                  <ConfirmSubmit
                    className={dangerButton}
                    message="Remove these game times? Free slots in them go away at the next build."
                  >
                    Remove
                  </ConfirmSubmit>
                </form>
              </li>
            ))}
          </ul>
        )}
        <GameTimesForm orgId={orgId} seasonId={seasonId} fields={setup.fields} divisions={setup.divisions} />
      </Section>

      <Section title="Days off" description="Dates with no games on any court, such as holidays.">
        <div className={`${card} flex flex-col gap-4`}>
          {setup.days_off.length === 0 ? (
            <p className={muted}>No days off in this season.</p>
          ) : (
            <ul className="flex flex-col gap-1 text-sm">
              {setup.days_off.map((dayOff) => (
                <li key={dayOff.id} className="flex items-center justify-between gap-2">
                  <span>
                    <span className="font-medium">{formatDateRange(dayOff.start_date, dayOff.end_date)}</span>
                    {dayOff.reason && <span className={muted}> · {dayOff.reason}</span>}
                  </span>
                  <form action={deleteDayOffAction}>
                    <input type="hidden" name="orgId" value={orgId} />
                    <input type="hidden" name="dayOffId" value={dayOff.id} />
                    <ConfirmSubmit className={dangerButton} message="Remove this day off?">
                      Remove
                    </ConfirmSubmit>
                  </form>
                </li>
              ))}
            </ul>
          )}
          <DayOffForm orgId={orgId} seasonStart={setup.season.start_date} seasonEnd={setup.season.end_date} />
        </div>
      </Section>
    </div>
  );
}
