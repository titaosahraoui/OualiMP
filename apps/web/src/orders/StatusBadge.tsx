import { Badge } from "@mantine/core";
import { useTranslation } from "react-i18next";

import type { OrderStatus } from "./queries";

const COLORS: Record<OrderStatus, string> = {
  awaiting_confirmation: "orange",
  open: "blue",
  in_progress: "cyan",
  completed: "green",
  closed_early: "gray",
};

export function StatusBadge({ status }: { status: OrderStatus }) {
  const { t } = useTranslation();
  return (
    <Badge color={COLORS[status]} variant="light">
      {t(`orderStatus.${status}`)}
    </Badge>
  );
}
