# Skeddie web app

The admin app: sign in, choose a season, set the scheduler options, build the schedule, and adjust and publish it. Built with Next.js 16 (App Router), React 19 and Tailwind CSS 4.

## Running it locally

1. Start the API (`apps/solver`) with the dev sign-in settings in the repo-root `.env`. See the root [README](../../README.md#running-the-api).
2. In this folder:

   ```powershell
   Copy-Item .env.example .env.local   # once
   npm install                         # once
   npm run dev                         # http://localhost:3000
   ```

3. Sign in with a seeded admin's email, for example `riley@riversideyouth.example.com`.

| Setting (`.env.local`) | Meaning |
| --- | --- |
| `SKEDDIE_API_URL` | Where the API runs. Only the Next.js server calls it. |
| `DEV_SIGN_IN` | `1` turns on the development sign-in page. It is always off in a production build. |
| `DEV_SIGN_IN_KEY_FILE` | The dev signing key created by `apps/solver/scripts/dev_auth.py keys`. |
| `AUTH_ISSUER`, `AUTH_AUDIENCE` | Must match the API's settings. |

## How it works

- **No token reaches the browser.** Signing in stores the API token in an httpOnly cookie. Pages and server actions run on the Next.js server and call the API with it, so there is no CORS and nothing for browser scripts to steal.
- **The API decides access.** Every call runs as the signed-in admin, and the API (with Postgres row-level security) refuses anything outside their organizations. The web app adds no permissions of its own.
- **Dev sign-in is temporary.** `lib/dev-token.ts` signs tokens with the dev key, mirroring `apps/solver/scripts/dev_auth.py`. A real identity provider will replace only the sign-in page and that file.
- **Cache Components is on.** Anything that reads the sign-in cookie renders inside `<Suspense>`, and nothing user-specific is cached. The Next.js docs for this version are in `node_modules/next/dist/docs/`.

## Screens

- `/`: the organizations you administer and their seasons.
- `/orgs/{org}/seasons/{season}`: **Schedule**.
  - Build schedule: generates slots from the game times, starts a run, and shows its progress.
  - The latest run's quality report, in words.
  - Day sheets, one week at a time: start times by courts.
  - Click a game to move it to an open slot or cancel it.
  - Publish the draft games.
- `/orgs/{org}/seasons/{season}/setup`: **Setup**. Each division's rules, the weekly game times (preferred or fallback), and days off.

Teams, courts and seasons are still created with `apps/solver/seed.py` or pgAdmin; see `docs/MVP.md`.

## Checks

```powershell
npm test        # unit tests of the pure helpers in lib/ (Node's built-in test runner)
npm run lint
npm run build   # includes the TypeScript check
```
