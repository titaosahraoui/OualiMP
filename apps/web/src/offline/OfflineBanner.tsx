import { Alert, Button, Group } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { IconWifiOff } from "../icons";

export function OfflineBanner({ onRetry }: { onRetry?: () => void }) {
  const { t } = useTranslation();
  return (
    <Alert color="yellow" role="status" py={6} px="md" radius={0} icon={<IconWifiOff size={16} stroke={1.8} />}>
      <Group justify="space-between" wrap="nowrap">
        {t("offline.banner")}
        {onRetry && (
          <Button size="compact-sm" variant="default" onClick={onRetry}>
            {t("offline.retry")}
          </Button>
        )}
      </Group>
    </Alert>
  );
}
