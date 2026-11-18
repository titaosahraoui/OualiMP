import { Badge, Container, Stack, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { api } from "../api/client";

function useApiHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/health");
      if (error || !data) throw new Error("unreachable");
      return data;
    },
    retry: false,
  });
}

export function HomePage() {
  const { t } = useTranslation();
  const health = useApiHealth();

  const status = health.isPending ? "checking" : health.isSuccess ? "online" : "unreachable";
  const color = { checking: "gray", online: "green", unreachable: "red" }[status];

  return (
    <Container size="sm" py="xl">
      <Stack gap="md">
        <Title order={1}>{t("app.name")}</Title>
        <Badge color={color} size="lg" variant="light">
          {t(`health.${status}`)}
        </Badge>
      </Stack>
    </Container>
  );
}
