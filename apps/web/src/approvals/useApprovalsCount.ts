import { useOverrideInbox, useRefundDecisions } from "./queries";

/** What is waiting in the Admin's À valider inbox; undefined until neither list has loaded. */
export function useApprovalsCount(enabled = true): number | undefined {
  const inbox = useOverrideInbox(enabled, true);
  const refunds = useRefundDecisions(enabled, true);
  if (!inbox.data && !refunds.data) return undefined;
  return (inbox.data?.length ?? 0) + (refunds.data?.length ?? 0);
}
