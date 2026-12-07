// Shared Tailwind class lists, so every screen's controls look the same.

export const button =
  "inline-flex items-center justify-center gap-2 rounded-md bg-zinc-900 px-3 py-1.5 text-sm font-medium " +
  "text-white hover:bg-zinc-700 disabled:cursor-not-allowed disabled:opacity-50 " +
  "dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300";

export const secondaryButton =
  "inline-flex items-center justify-center gap-2 rounded-md border border-zinc-300 px-3 py-1.5 text-sm " +
  "font-medium hover:bg-zinc-100 disabled:cursor-not-allowed disabled:opacity-50 " +
  "dark:border-zinc-700 dark:hover:bg-zinc-800";

export const dangerButton =
  "inline-flex items-center justify-center rounded-md px-2 py-1 text-sm font-medium text-red-700 " +
  "hover:bg-red-50 disabled:opacity-50 dark:text-red-400 dark:hover:bg-red-950";

export const input =
  "rounded-md border border-zinc-300 bg-white px-2 py-1 text-sm dark:border-zinc-700 dark:bg-zinc-900";

export const card = "rounded-lg border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-950";

export const muted = "text-sm text-zinc-600 dark:text-zinc-400";

export const errorText = "text-sm text-red-700 dark:text-red-400";

export const successText = "text-sm text-emerald-700 dark:text-emerald-400";
