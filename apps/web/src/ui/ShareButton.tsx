import { Button } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { IconShare } from "../icons";

/**
 * Shares a page link through the phone's own share sheet (Web Share).
 * Only the title and the link are shared: whoever opens it must still sign in.
 * Hidden where the browser cannot share.
 */
export function ShareButton({ title, url }: { title: string; url: string }) {
  const { t } = useTranslation();
  if (typeof navigator === "undefined" || typeof navigator.share !== "function") return null;

  // share() is called straight from the click, with nothing awaited before it: iOS requires the user gesture.
  const share = () => {
    navigator.share({ title, url }).catch((error: unknown) => {
      // AbortError is the user closing the share sheet: not a failure.
      if (error instanceof DOMException && error.name === "AbortError") return;
      console.warn("Web Share failed", error);
    });
  };

  return (
    <Button variant="default" leftSection={<IconShare size={16} />} onClick={share}>
      {t("share.button")}
    </Button>
  );
}
