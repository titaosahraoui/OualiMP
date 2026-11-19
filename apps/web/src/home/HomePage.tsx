import { Badge, Stack, Text } from "@mantine/core";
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

  return (
    <Stack gap="md" align="flex-start">
      <Text size="xl">{t("shell.welcome", { name: user?.full_name ?? "" })}</Text>
      <Badge color={color} size="lg" variant="light">
        {t(`health.${status}`)}
      </Badge>
    </Stack>
  );
}
