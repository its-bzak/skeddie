import type { NextRequest } from "next/server";

import { apiResponse, isId } from "@/lib/api";

// The run's latest status, for the progress display to poll. Passes the API's
// answer through, so a signed-out browser gets 401 rather than a redirect.
export async function GET(_request: NextRequest, context: RouteContext<"/api/runs/[orgId]/[runId]">) {
  const { orgId, runId } = await context.params;
  if (!isId(orgId) || !isId(runId)) {
    return Response.json({ detail: "Scheduling run not found" }, { status: 404 });
  }
  const response = await apiResponse(`/orgs/${orgId}/schedule-runs/${runId}`);
  return new Response(response.body, {
    status: response.status,
    headers: { "Content-Type": "application/json" },
  });
}
