"use client";

import { useEffect, useRef, useState, useTransition } from "react";

import { button, dangerButton, errorText, input, muted, secondaryButton } from "@/components/styles";
import {
  type Busy,
  type DaySheet,
  type OpenSlot,
  type SheetGame,
  teamsPlayingDuring,
} from "@/lib/daysheet";
import { formatClock, formatDate } from "@/lib/format";

import { cancelGameAction, moveGameAction } from "./actions";

type Filter = { divisionId: string | null; teamId: string | null };
type Selected = { game: SheetGame; date: string; time: string; court: string };

export function ScheduleBoard({
  orgId,
  days,
  openSlots,
  busy,
  filter,
}: {
  orgId: string;
  days: DaySheet[];
  openSlots: { date: string; slots: OpenSlot[] }[];
  busy: Busy;
  filter: Filter;
}) {
  const [selected, setSelected] = useState<Selected | null>(null);
  const matches = (game: SheetGame) =>
    (!filter.divisionId || game.divisionId === filter.divisionId) &&
    (!filter.teamId || game.home.id === filter.teamId || game.away.id === filter.teamId);

  return (
    <div className="flex flex-col gap-6">
      {days.map((day) => (
        <section key={day.date} className="flex flex-col gap-2">
          <h3 className="font-semibold">{formatDate(day.date)}</h3>
          <div className="overflow-x-auto">
            <table className="w-full min-w-max border-collapse text-sm">
              <thead>
                <tr>
                  <th className="w-20 p-1 text-left font-medium text-zinc-500">Time</th>
                  {day.courts.map((court) => (
                    <th key={court.id} className="p-1 text-left font-medium">
                      {court.name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {day.rows.map((row) => (
                  <tr key={row.time} className="align-top">
                    <td className="p-1 whitespace-nowrap text-zinc-500">{formatClock(row.time)}</td>
                    {row.cells.map((cell, index) => (
                      <td key={day.courts[index].id} className="p-1">
                        {cell === null ? (
                          <div className="h-full min-h-12 rounded bg-zinc-100 dark:bg-zinc-900" />
                        ) : cell.game ? (
                          <button
                            type="button"
                            onClick={() =>
                              setSelected({
                                game: cell.game!,
                                date: day.date,
                                time: row.time,
                                court: day.courts[index].name,
                              })
                            }
                            className={
                              "flex w-full min-w-40 flex-col rounded border px-2 py-1 text-left hover:ring-2 hover:ring-zinc-400 " +
                              (cell.game.status === "Published" ? "border-solid " : "border-dashed ") +
                              (cell.isFallback
                                ? "border-amber-400 bg-amber-50 dark:border-amber-700 dark:bg-amber-950 "
                                : "border-zinc-300 bg-white dark:border-zinc-700 dark:bg-zinc-950 ") +
                              (matches(cell.game) ? "" : "opacity-25")
                            }
                          >
                            <span className="text-xs text-zinc-500">
                              {cell.game.divisionName} · {cell.game.status}
                            </span>
                            <span className="font-medium">{cell.game.home.name}</span>
                            <span>vs {cell.game.away.name}</span>
                          </button>
                        ) : (
                          <div
                            className={
                              "flex min-h-12 items-center rounded border border-dotted px-2 text-xs text-zinc-400 " +
                              (cell.isFallback ? "border-amber-300 dark:border-amber-800" : "border-zinc-300 dark:border-zinc-700")
                            }
                          >
                            open{cell.isFallback ? " · fallback" : ""}
                          </div>
                        )}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}
      {selected && (
        <GameDialog
          key={selected.game.id}
          orgId={orgId}
          selected={selected}
          openSlots={openSlots}
          busy={busy}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  );
}

function GameDialog({
  orgId,
  selected,
  openSlots,
  busy,
  onClose,
}: {
  orgId: string;
  selected: Selected;
  openSlots: { date: string; slots: OpenSlot[] }[];
  busy: Busy;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [date, setDate] = useState(
    openSlots.find((day) => day.date >= selected.date)?.date ?? openSlots[0]?.date ?? "",
  );
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const { game } = selected;
  const teams = [game.home.id, game.away.id];
  const names = new Map([
    [game.home.id, game.home.name],
    [game.away.id, game.away.name],
  ]);

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  function run(work: () => Promise<{ error: string | null }>) {
    setError(null);
    startTransition(async () => {
      const result = await work();
      if (result.error) {
        setError(result.error);
      } else {
        onClose();
      }
    });
  }

  const day = openSlots.find((d) => d.date === date);

  return (
    <dialog
      ref={dialog}
      onClose={onClose}
      className="m-auto w-full max-w-lg rounded-lg border border-zinc-200 bg-white p-0 text-zinc-900 backdrop:bg-black/40 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-100"
    >
      <div className="flex flex-col gap-4 p-5">
        <div>
          <p className={muted}>
            {game.divisionName} · {game.status}
          </p>
          <h2 className="text-lg font-semibold">
            {game.home.name} vs {game.away.name}
          </h2>
          <p className={muted}>
            {formatDate(selected.date)} · {formatClock(selected.time)} · {selected.court}
          </p>
        </div>

        <div className="flex flex-col gap-2">
          <h3 className="font-medium">Move to an open slot</h3>
          {openSlots.length === 0 ? (
            <p className={muted}>There are no open slots.</p>
          ) : (
            <>
              <select className={input} value={date} onChange={(e) => setDate(e.target.value)}>
                {openSlots.map((d) => (
                  <option key={d.date} value={d.date}>
                    {formatDate(d.date)} ({d.slots.length} open)
                  </option>
                ))}
              </select>
              <ul className="flex max-h-64 flex-col gap-1 overflow-y-auto">
                {day?.slots.map((slot) => {
                  const clashes = teamsPlayingDuring(busy, teams, slot.start, slot.end, game.id);
                  return (
                    <li key={slot.id} className="flex items-center justify-between gap-2 text-sm">
                      <span>
                        {formatClock(slot.time)} · {slot.court}
                        {slot.isFallback && <span className="text-amber-700 dark:text-amber-400"> · fallback</span>}
                        {clashes.length > 0 && (
                          <span className={muted}>
                            {" "}
                            · {clashes.map((id) => names.get(id)).join(" and ")} already{" "}
                            {clashes.length === 1 ? "plays" : "play"} then
                          </span>
                        )}
                      </span>
                      <button
                        type="button"
                        className={secondaryButton}
                        disabled={pending || clashes.length > 0}
                        onClick={() => run(() => moveGameAction(orgId, game.id, slot.id))}
                      >
                        Move here
                      </button>
                    </li>
                  );
                })}
              </ul>
            </>
          )}
        </div>

        {error && <p className={errorText}>{error}</p>}

        <div className="flex items-center justify-between gap-2 border-t border-zinc-200 pt-4 dark:border-zinc-800">
          <button
            type="button"
            className={dangerButton}
            disabled={pending}
            onClick={() => {
              if (window.confirm(`Cancel ${game.home.name} vs ${game.away.name}? Its slot becomes open.`)) {
                run(() => cancelGameAction(orgId, game.id));
              }
            }}
          >
            Cancel game
          </button>
          <button type="button" className={button} onClick={onClose} disabled={pending}>
            Close
          </button>
        </div>
      </div>
    </dialog>
  );
}
