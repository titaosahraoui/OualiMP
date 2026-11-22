import { Alert, Button, Card, SimpleGrid, Stack, Text, Title } from "@mantine/core";
import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link, Navigate } from "react-router-dom";

import { api } from "../api/client";
import { useAuth, type Role } from "../auth/AuthProvider";
import { useOrderIncreases } from "../orders/increaseQueries";
import { ORDERS_MAX, useOrders } from "../orders/queries";
import { TaskCard } from "./TaskCard";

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

/** How many items a list holds, "200+" at the list cap, or null when it could not be loaded. */
function countOf(list: UseQueryResult<unknown[]>): number | string | null {
  if (!list.isSuccess) return null;
  return list.data.length >= ORDERS_MAX ? `${ORDERS_MAX}+` : list.data.length;
}

/** The Commercial Agent's follow-ups, which the Manager shares. */
function SalesTasks({ manager }: { manager: boolean }) {
  const { t } = useTranslation();
  // Sales only: Internal Orders wait for a Manager, not the cash desk (and get their own card).
  const awaiting = useOrders({ status: "awaiting_confirmation", kind: "sale", limit: ORDERS_MAX });
  const delivering = useOrders({ status: "in_progress", limit: ORDERS_MAX });
  return (
    <>
      <TaskCard label={t("home.awaitingCashier")} count={countOf(awaiting)} to="/orders?status=awaiting_confirmation" />
      <TaskCard label={t("home.delivering")} count={countOf(delivering)} to="/orders?status=in_progress" />
      {manager && <InternalToApprove />}
    </>
  );
}

/** Internal Orders only a Manager approves; left waiting, they hold up a site. */
function InternalToApprove() {
  const { t } = useTranslation();
  const internal = useOrders({ status: "awaiting_confirmation", kind: "internal", limit: ORDERS_MAX });
  return (
    <TaskCard label={t("home.internalToApprove")} count={countOf(internal)} to="/orders?status=awaiting_confirmation" tone="attention" />
  );
}

function CashierTasks() {
  const { t } = useTranslation();
  const orders = useOrders({ status: "awaiting_confirmation", kind: "sale", limit: ORDERS_MAX });
  const increases = useOrderIncreases({ status: "pending", limit: ORDERS_MAX });
  return (
    <>
      <TaskCard label={t("home.ordersToConfirm")} count={countOf(orders)} to="/cash/orders" tone="attention" />
      <TaskCard label={t("home.increasesToConfirm")} count={countOf(increases)} to="/cash/orders" tone="attention" />
    </>
  );
}

const SHORTCUT: Partial<Record<Role, { to: string; label: string }>> = {
  commercial_agent: { to: "/orders/new", label: "nav.newOrder" },
  manager: { to: "/orders/new", label: "nav.newOrder" },
  cashier: { to: "/cash/deposits/new", label: "home.recordDeposit" },
};

/** Each role lands on its to-do list. The Admin lands on the dashboard and the Gate Guard on the gate. */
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

  const today = new Intl.DateTimeFormat("fr-FR", {
    timeZone: "Africa/Algiers",
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(new Date());
  const role = user?.role;
  const shortcut = role ? SHORTCUT[role] : undefined;

  return (
    <Stack maw={880}>
      {health.isError && (
        <Alert color="red" role="alert">
          {t("health.unreachable")}
        </Alert>
      )}
      <Card>
        <Stack gap="xs">
          <Title order={2}>{t("shell.welcome", { name: user?.full_name ?? "" })}</Title>
          <Text c="dimmed" tt="capitalize">
            {user ? `${t(`roles.${user.role}`)} · ${today}` : today}
          </Text>
        </Stack>
      </Card>
      <SimpleGrid cols={{ base: 1, sm: 2, md: 3 }}>
        {(role === "commercial_agent" || role === "manager") && <SalesTasks manager={role === "manager"} />}
        {role === "cashier" && <CashierTasks />}
      </SimpleGrid>
      {shortcut && (
        <Button component={Link} to={shortcut.to} variant="light" w="fit-content">
          {t(shortcut.label)}
        </Button>
      )}
    </Stack>
  );
}
