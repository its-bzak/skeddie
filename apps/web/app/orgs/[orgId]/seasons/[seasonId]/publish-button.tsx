"use client";

import { ConfirmSubmit } from "@/components/confirm-submit";
import { button } from "@/components/styles";
import { plural } from "@/lib/format";

import { publishAction } from "./actions";

export function PublishButton({ orgId, seasonId, drafts }: { orgId: string; seasonId: string; drafts: number }) {
  return (
    <form action={publishAction}>
      <input type="hidden" name="orgId" value={orgId} />
      <input type="hidden" name="seasonId" value={seasonId} />
      <ConfirmSubmit
        className={button}
        message={`Publish ${plural(drafts, "draft game")}? Published games are kept when the schedule is rebuilt.`}
      >
        Publish {plural(drafts, "draft game")}
      </ConfirmSubmit>
    </form>
  );
}
