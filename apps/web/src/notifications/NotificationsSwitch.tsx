import { Stack, Switch, Text } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { usePush } from "./usePush";

/** The Admin's notifications switch. Hidden where push cannot work; disabled, with a hint, once the phone refused it. */
export function NotificationsSwitch() {
  const { t } = useTranslation();
  const { state, failed, pending, enable, disable } = usePush();
  if (!state || state === "unsupported") return null;
  return (
    <Stack gap={4}>
      <Switch
        label={t("notifications.switch")}
        checked={state === "on"}
        disabled={state === "denied" || pending}
        onChange={(e) => {
          // Straight from the tap: no await before the permission prompt.
          if (e.currentTarget.checked) void enable();
          else void disable();
        }}
      />
      {state === "denied" && (
        <Text size="xs" c="dimmed">
          {t("notifications.denied")}
        </Text>
      )}
      {failed && (
        <Text size="xs" c="red" role="alert">
          {t("notifications.failed")}
        </Text>
      )}
    </Stack>
  );
}
