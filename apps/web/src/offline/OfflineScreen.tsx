import { Button, Stack, Text, Title } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { IconRefresh } from "../icons";

/** Shown in place of a page that has nothing to show and cannot load it. */
export function OfflineScreen({ onRetry }: { onRetry: () => void }) {
  const { t } = useTranslation();
  return (
    <Stack align="center" gap="sm" py="xl" ta="center">
      <Title order={3}>{t("offline.title")}</Title>
      <Text c="dimmed">{t("offline.body")}</Text>
      <Button variant="default" leftSection={<IconRefresh size={16} stroke={1.6} />} onClick={onRetry}>
        {t("offline.retry")}
      </Button>
    </Stack>
  );
}
