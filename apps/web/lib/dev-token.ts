import "server-only";

import { sign } from "node:crypto";
import { readFile } from "node:fs/promises";
import path from "node:path";

// Local-development sign-in, until an identity provider is chosen. Mirrors
// apps/solver/scripts/dev_auth.py: tokens are signed with the dev key in
// apps/solver/.dev-auth/, which only an API pointed at the dev JWKS accepts.

const KEY_ID = "skeddie-dev";
export const DEV_TOKEN_HOURS = 8;

export function devSignInEnabled(): boolean {
  return process.env.DEV_SIGN_IN === "1" && process.env.NODE_ENV !== "production";
}

const base64url = (data: string | Buffer) => Buffer.from(data).toString("base64url");

export async function devToken(email: string): Promise<string> {
  const keyFile = process.env.DEV_SIGN_IN_KEY_FILE;
  const issuer = process.env.AUTH_ISSUER;
  const audience = process.env.AUTH_AUDIENCE;
  if (!devSignInEnabled() || !keyFile || !issuer || !audience) {
    throw new Error("Dev sign-in needs DEV_SIGN_IN=1, DEV_SIGN_IN_KEY_FILE, AUTH_ISSUER and AUTH_AUDIENCE.");
  }

  const now = Math.floor(Date.now() / 1000);
  const header = { alg: "RS256", typ: "JWT", kid: KEY_ID };
  const claims = {
    iss: issuer,
    aud: audience,
    sub: `dev|${email.toLowerCase()}`,
    email,
    email_verified: true,
    iat: now,
    exp: now + DEV_TOKEN_HOURS * 3600,
  };
  const signingInput = `${base64url(JSON.stringify(header))}.${base64url(JSON.stringify(claims))}`;
  const privateKey = await readFile(path.resolve(keyFile), "utf8");
  return `${signingInput}.${base64url(sign("RSA-SHA256", Buffer.from(signingInput), privateKey))}`;
}
