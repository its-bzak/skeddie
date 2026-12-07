"use server";

import { redirect } from "next/navigation";

import { apiResponse } from "@/lib/api";
import { DEV_TOKEN_HOURS, devSignInEnabled, devToken } from "@/lib/dev-token";
import { endSession, startSession } from "@/lib/session";

export type SignInState = { error: string | null; email: string };

export async function signIn(_previous: SignInState, formData: FormData): Promise<SignInState> {
  const email = String(formData.get("email") ?? "").trim();
  if (!devSignInEnabled()) {
    return { error: "Sign-in isn't configured on this server.", email };
  }
  if (!/^[^@\s]+@[^@\s]+$/.test(email)) {
    return { error: "Enter an email address.", email };
  }

  let token: string;
  let status: number;
  try {
    token = await devToken(email);
    // The API decides who may sign in: an existing Skeddie user with this email.
    status = (await apiResponse("/me", { token })).status;
  } catch (error) {
    const reason = error instanceof TypeError ? "the Skeddie API isn't reachable" : String(error);
    return { error: `Couldn't sign in: ${reason}.`, email };
  }
  if (status === 403) {
    return { error: "No Skeddie account matches that email.", email };
  }
  if (status !== 200) {
    return { error: `The API refused the sign-in (HTTP ${status}). Is it running with the dev AUTH settings?`, email };
  }

  await startSession(token, DEV_TOKEN_HOURS * 3600);
  redirect("/");
}

export async function signOut(): Promise<void> {
  await endSession();
  redirect("/sign-in");
}
