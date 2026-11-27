import { Button, Card, Group, Stack, Text } from "@mantine/core";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { usePush } from "./usePush";

const DISMISSED_KEY = "oualimp.pushCard.dismissed";

function wasDismissed(): boolean {
  try {
    return window.localStorage.getItem(DISMISSED_KEY) !== null;
  } catch {
    return false;
  }
}

function remember() {
  try {
    window.localStorage.setItem(DISMISSED_KEY, "1");
  } catch {
    // Blocked storage: the card only returns on the next visit.
  }
}

/** Offers the Admin push notifications once, in the installed app, while they are still off. */
export function EnableNotificationsCard() {
  const { t } = useTranslation();
  const { state, failed, pending, enable } = usePush();
  const [dismissed, setDismissed] = useState(wasDismissed);
  if (state !== "off" || dismissed) return null;
  return (
    <Card>
      <Stack gap="sm">
        <Text size="sm">{t("notifications.cardBody")}</Text>
        {failed && (
          <Text size="sm" c="red" role="alert">
            {t("notifications.failed")}
          </Text>
        )}
        <Group gap="sm">
          <Button size="xs" loading={pending} disabled={pending} onClick={() => void enable()}>
            {t("notifications.enable")}
          </Button>
          <Button
            size="xs"
            variant="subtle"
            onClick={() => {
              remember();
              setDismissed(true);
            }}
          >
            {t("notifications.later")}
          </Button>
        </Group>
      </Stack>
    </Card>
  );
}
