import Link from "next/link";
import { Suspense } from "react";

import { card, muted, secondaryButton } from "@/components/styles";
import { getMe, getSeasons } from "@/lib/api";
import { formatDateRange } from "@/lib/format";

import { signOut } from "./sign-in/actions";

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-12">
      <h1 className="text-2xl font-semibold tracking-tight">Skeddie</h1>
      <Suspense fallback={<p className={muted}>Loading your organizations…</p>}>
        <SeasonPicker />
      </Suspense>
    </main>
  );
}

async function SeasonPicker() {
  const me = await getMe();
  const organizations = await Promise.all(
    me.organizations.map(async (organization) => ({ organization, seasons: await getSeasons(organization.id) })),
  );

  return (
    <>
      <div className="flex items-center justify-between gap-4">
        <p className={muted}>
          Signed in as {me.first_name} {me.last_name} ({me.email})
        </p>
        <form action={signOut}>
          <button className={secondaryButton}>Sign out</button>
        </form>
      </div>
      {organizations.length === 0 && <p>You aren&apos;t an admin of any organization yet.</p>}
      {organizations.map(({ organization, seasons }) => (
        <section key={organization.id} className={card}>
          <h2 className="text-lg font-semibold">{organization.name}</h2>
          {seasons.length === 0 ? (
            <p className={muted}>No seasons yet.</p>
          ) : (
            <ul className="mt-2 flex flex-col gap-1">
              {seasons.map((season) => (
                <li key={season.id}>
                  <Link
                    className="font-medium underline-offset-4 hover:underline"
                    href={`/orgs/${organization.id}/seasons/${season.id}`}
                  >
                    {season.name}
                  </Link>{" "}
                  <span className={muted}>
                    · {season.sport} · {formatDateRange(season.start_date, season.end_date, true)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      ))}
    </>
  );
}
