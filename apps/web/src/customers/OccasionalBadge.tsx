import { Badge } from "@mantine/core";
import { useTranslation } from "react-i18next";

/** Marks a Walk-in Customer (recorded from a name when an Order was taken). */
export function OccasionalBadge({ show }: { show: boolean | undefined }) {
  const { t } = useTranslation();
  if (!show) return null;
  return (
    <Badge color="gray" variant="light" tt="none">
      {t("customers.occasional.badge")}
    </Badge>
  );
}
