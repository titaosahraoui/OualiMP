import { Button, Group, Notification } from "@mantine/core";
import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { useRegisterSW } from "virtual:pwa-register/react";

const HOUR_MS = 60 * 60_000;

/** Offers a waiting service-worker update. Never reloads on its own: the user decides. */
export function UpdatePrompt() {
  const { t } = useTranslation();
  const registration = useRef<ServiceWorkerRegistration | undefined>(undefined);
  // Offline, update() rejects: nobody is waiting on it, so the failure is swallowed.
  const check = useRef(async () => {
    try {
      await registration.current?.update();
    } catch {
      // still offline; the next check tries again
    }
  });
  const timer = useRef<ReturnType<typeof setInterval> | undefined>(undefined);
  const {
    needRefresh: [needRefresh, setNeedRefresh],
    updateServiceWorker,
  } = useRegisterSW({
    onRegisteredSW(_url, r) {
      registration.current = r;
      clearInterval(timer.current);
      timer.current = setInterval(() => void check.current(), HOUR_MS);
    },
  });

  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState === "visible") void check.current();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      document.removeEventListener("visibilitychange", onVisible);
      clearInterval(timer.current);
    };
  }, []);

  if (!needRefresh) return null;
  return (
    <Notification
      className="update-prompt"
      withCloseButton={false}
      role="status"
      title={t("update.title")}
    >
      <Group gap="xs" mt="xs">
        <Button size="compact-sm" onClick={() => void updateServiceWorker(true)}>
          {t("update.apply")}
        </Button>
        <Button size="compact-sm" variant="default" onClick={() => setNeedRefresh(false)}>
          {t("update.later")}
        </Button>
      </Group>
    </Notification>
  );
}
