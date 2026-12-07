"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { label: "Schedule", path: "" },
  { label: "Setup", path: "/setup" },
];

export function SeasonTabs({ base }: { base: string }) {
  const pathname = usePathname();
  return (
    <nav className="flex gap-1" aria-label="Season">
      {TABS.map((tab) => {
        const href = `${base}${tab.path}`;
        const active = pathname === href;
        return (
          <Link
            key={tab.label}
            href={href}
            aria-current={active ? "page" : undefined}
            className={
              "rounded-md px-3 py-1.5 text-sm font-medium " +
              (active
                ? "bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900"
                : "text-zinc-700 hover:bg-zinc-200 dark:text-zinc-300 dark:hover:bg-zinc-800")
            }
          >
            {tab.label}
          </Link>
        );
      })}
    </nav>
  );
}
