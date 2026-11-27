import { Alert } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { IconWifiOff } from "../icons";

export function OfflineBanner() {
  const { t } = useTranslation();
  return (
    <Alert color="yellow" role="status" py={6} px="md" radius={0} icon={<IconWifiOff size={16} stroke={1.8} />}>
      {t("offline.banner")}
    </Alert>
  );
}
