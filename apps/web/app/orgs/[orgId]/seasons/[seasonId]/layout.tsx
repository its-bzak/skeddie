import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { signOut } from "@/app/sign-in/actions";
import { SeasonTabs } from "@/components/season-tabs";
import { muted, secondaryButton } from "@/components/styles";
import { getMe, getSeasons } from "@/lib/api";
import { formatDateRange } from "@/lib/format";

type SeasonParams = Promise<{ orgId: string; seasonId: string }>;

export default function SeasonLayout({ children, params }: LayoutProps<"/orgs/[orgId]/seasons/[seasonId]">) {
  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6 px-4 py-6">
      <Suspense fallback={<div className="h-24" />}>
        <SeasonHeader params={params} />
      </Suspense>
      {children}
    </div>
  );
}

async function SeasonHeader({ params }: { params: SeasonParams }) {
  const { orgId, seasonId } = await params;
  const [me, seasons] = await Promise.all([getMe(), getSeasons(orgId)]);
  const organization = me.organizations.find((o) => o.id === orgId);
  const season = seasons.find((s) => s.id === seasonId);
  if (!organization || !season) {
    notFound();
  }

  return (
    <header className="flex flex-col gap-3 border-b border-zinc-200 pb-3 dark:border-zinc-800">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <Link href="/" className={`${muted} hover:underline`}>
            {organization.name}
          </Link>
          <h1 className="text-xl font-semibold tracking-tight">
            {season.name}{" "}
            <span className="text-base font-normal text-zinc-600 dark:text-zinc-400">
              · {season.sport} · {formatDateRange(season.start_date, season.end_date, true)}
            </span>
          </h1>
        </div>
        <form action={signOut}>
          <button className={secondaryButton}>Sign out</button>
        </form>
      </div>
      <SeasonTabs base={`/orgs/${orgId}/seasons/${seasonId}`} />
    </header>
  );
}
