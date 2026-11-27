import { Badge } from "@mantine/core";

import { useApprovalsCount } from "../approvals/useApprovalsCount";

/** The pending count of the Admin's À valider inbox; nothing when it is empty. */
export function ApprovalsBadge() {
  const count = useApprovalsCount() ?? 0;
  return count > 0 ? (
    <Badge size="sm" circle color="red" aria-label={String(count)}>
      {count}
    </Badge>
  ) : null;
}
