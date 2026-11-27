import { Badge } from "@mantine/core";

import { useOverrideInbox, useRefundDecisions } from "../approvals/queries";

/** The pending count of the Admin's À valider inbox; nothing when it is empty. */
export function ApprovalsBadge() {
  const inbox = useOverrideInbox(true, true);
  const refunds = useRefundDecisions(true, true);
  const count = (inbox.data?.length ?? 0) + (refunds.data?.length ?? 0);
  return count > 0 ? (
    <Badge size="sm" circle color="red" aria-label={String(count)}>
      {count}
    </Badge>
  ) : null;
}
