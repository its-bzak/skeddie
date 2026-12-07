"use client";

import { useActionState } from "react";

import { button, errorText, input } from "@/components/styles";

import { signIn } from "./actions";

export function SignInForm() {
  const [state, action, pending] = useActionState(signIn, { error: null, email: "" });

  return (
    <form action={action} className="flex flex-col gap-3">
      <label className="flex flex-col gap-1 text-sm font-medium">
        Email
        <input
          className={input}
          type="email"
          name="email"
          defaultValue={state.email}
          autoComplete="email"
          required
        />
      </label>
      <button className={button} disabled={pending}>
        {pending ? "Signing in…" : "Sign in"}
      </button>
      {state.error && (
        <p className={errorText} aria-live="polite">
          {state.error}
        </p>
      )}
    </form>
  );
}
