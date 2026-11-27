import { Anchor, Button, Card, Group, Modal, Stack, Text, ThemeIcon } from "@mantine/core";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { IconPlus, IconShare, IconSquarePlus, type Icon } from "../icons";
import { isIosSafari, isStandalone } from "./standalone";

const DISMISSED_KEY = "oualimp.installGuide.dismissed";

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
    // Private mode or blocked storage: the guide only returns on the next visit.
  }
}

const STEPS: { icon: Icon; label: string }[] = [
  { icon: IconShare, label: "installGuide.stepShare" },
  { icon: IconSquarePlus, label: "installGuide.stepHomeScreen" },
  { icon: IconPlus, label: "installGuide.stepAdd" },
];

function Steps() {
  const { t } = useTranslation();
  return (
    <Stack gap="xs">
      <Text size="sm">{t("installGuide.why")}</Text>
      {STEPS.map(({ icon: StepIcon, label }, i) => (
        <Group key={label} wrap="nowrap" gap="sm">
          <ThemeIcon variant="light" size="lg" aria-hidden>
            <StepIcon size={18} />
          </ThemeIcon>
          <Text size="sm">{`${i + 1}. ${t(label)}`}</Text>
        </Group>
      ))}
    </Stack>
  );
}

/**
 * How to add OualiMP to the iPhone Home Screen. Only in iOS Safari, never in the installed app.
 * The card (Home) can be dismissed for good; the link (login) opens the same steps in a dialog.
 */
export function InstallGuide({ variant = "card" }: { variant?: "card" | "link" }) {
  const { t } = useTranslation();
  const [dismissed, setDismissed] = useState(wasDismissed);
  const [opened, setOpened] = useState(false);

  if (!isIosSafari() || isStandalone() || dismissed) return null;

  if (variant === "link") {
    return (
      <>
        <Anchor component="button" type="button" size="sm" onClick={() => setOpened(true)}>
          {t("installGuide.link")}
        </Anchor>
        <Modal opened={opened} onClose={() => setOpened(false)} title={t("installGuide.title")}>
          <Steps />
        </Modal>
      </>
    );
  }

  return (
    <Card>
      <Stack gap="sm">
        <Text fw={600}>{t("installGuide.title")}</Text>
        <Steps />
        <Button
          variant="subtle"
          size="xs"
          w="fit-content"
          onClick={() => {
            remember();
            setDismissed(true);
          }}
        >
          {t("installGuide.dismiss")}
        </Button>
      </Stack>
    </Card>
  );
}
