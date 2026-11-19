import { Badge, Card, Group, Stack, Text, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Navigate } from "react-router-dom";

import { api } from "../api/client";
import { useAuth } from "../auth/AuthProvider";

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
  const { user } = useAuth();
  const health = useApiHealth();

  if (user?.role === "gate_guard") {
    return <Navigate to="/gate" replace />;
  }
  if (user?.role === "admin") {
    return <Navigate to="/admin/dashboard" replace />;
  }

  const status = health.isPending ? "checking" : health.isSuccess ? "online" : "unreachable";
  const color = { checking: "gray", online: "green", unreachable: "red" }[status];

  const today = new Intl.DateTimeFormat("fr-FR", {
    timeZone: "Africa/Algiers",
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(new Date());

  return (
    <Card maw={640}>
      <Stack gap="xs">
        <Title order={2}>{t("shell.welcome", { name: user?.full_name ?? "" })}</Title>
        <Text c="dimmed" tt="capitalize">
          {user ? `${t(`roles.${user.role}`)} · ${today}` : today}
        </Text>
        <Group mt="sm">
          <Badge color={color} size="lg" variant="dot">
            {t(`health.${status}`)}
          </Badge>
        </Group>
      </Stack>
    </Card>
  );
}
