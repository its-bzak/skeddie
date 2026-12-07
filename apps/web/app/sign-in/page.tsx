import { card, muted } from "@/components/styles";
import { devSignInEnabled } from "@/lib/dev-token";

import { SignInForm } from "./sign-in-form";

// The seed data's admins (apps/solver/seed.py), listed only in development.
const SEEDED_ADMINS = [
  "riley@riversideyouth.example.com",
  "dan@dansorg.example.com",
  "admin@eastonyouth.example.com",
];

export default function SignInPage() {
  return (
    <main className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center gap-6 px-4 py-16">
      <h1 className="text-2xl font-semibold tracking-tight">Sign in to Skeddie</h1>
      {devSignInEnabled() ? (
        <div className={`${card} flex flex-col gap-4`}>
          <p className={muted}>Development sign-in: enter the email of an organization admin.</p>
          <SignInForm />
          <p className={muted}>Seeded admins: {SEEDED_ADMINS.join(", ")}</p>
        </div>
      ) : (
        <p className={muted}>
          Sign-in isn&apos;t configured on this server. For local development, set DEV_SIGN_IN=1 (see
          apps/web/README.md).
        </p>
      )}
    </main>
  );
}
