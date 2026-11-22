import { Badge } from "@mantine/core";
import { useTranslation } from "react-i18next";

import type { OrderStatus } from "./queries";

/**
 * The status a person reads. The API stores an Order cancelled before Payment Confirmation as
 * `closed_early` with a cancel reason; it reads "Annulée", not "Clôturée".
 */
export type DisplayStatus = OrderStatus | "cancelled";

export function displayStatus(order: { status: OrderStatus; cancel_reason?: string | null }): DisplayStatus {
  return order.status === "closed_early" && order.cancel_reason ? "cancelled" : order.status;
}

const COLORS: Record<DisplayStatus, string> = {
  awaiting_confirmation: "orange",
  open: "blue",
  in_progress: "cyan",
  completed: "green",
  closed_early: "gray",
  cancelled: "red",
};

export function StatusBadge({ status }: { status: DisplayStatus }) {
  const { t } = useTranslation();
  return (
    <Badge color={COLORS[status]} variant="light">
      {t(`orderStatus.${status}`)}
    </Badge>
  );
}
