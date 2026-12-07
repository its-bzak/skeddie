"use client";

import { button, card, muted } from "@/components/styles";

export default function SeasonError({ error, retry }: { error: unknown; retry: () => void }) {
  return (
    <div className={`${card} flex flex-col items-start gap-3`}>
      <h2 className="text-lg font-semibold">Something went wrong</h2>
      <p className={muted}>
        {error instanceof Error ? error.message : "The page couldn't be loaded."} If the Skeddie API isn&apos;t
        running, start it and try again.
      </p>
      <button className={button} onClick={() => retry()}>
        Try again
      </button>
    </div>
  );
}
