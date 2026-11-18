import { AppShell as MantineShell, Burger, Button, Group, NavLink, Text, Title } from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link, Outlet, useLocation } from "react-router-dom";

import { useAuth } from "../auth/AuthProvider";

const ADMIN_NAV = [
  { to: "/admin/plants", label: "nav.plants" },
  { to: "/admin/users", label: "nav.users" },
  { to: "/admin/ceilings", label: "nav.ceilings" },
  { to: "/admin/audit", label: "nav.audit" },
] as const;

export function AppShell() {
  const { t } = useTranslation();
  const { user, logout } = useAuth();
  const queryClient = useQueryClient();
  const location = useLocation();
  const [opened, { toggle }] = useDisclosure();
  const isAdmin = user?.role === "admin";

  return (
    <MantineShell
      header={{ height: 56 }}
      navbar={isAdmin ? { width: 220, breakpoint: "sm", collapsed: { mobile: !opened } } : undefined}
      padding="md"
    >
      <MantineShell.Header>
        <Group h="100%" px="md" justify="space-between" wrap="nowrap">
          <Group gap="sm" wrap="nowrap">
            {isAdmin && <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" />}
            <Title order={3}>{t("app.name")}</Title>
          </Group>
          <Group gap="xs" wrap="nowrap">
            {user && (
              <Text size="sm" c="dimmed" visibleFrom="sm">
                {user.full_name} · {t(`roles.${user.role}`)}
              </Text>
            )}
            <Button variant="subtle" size="xs" onClick={() => queryClient.invalidateQueries()}>
              {t("shell.refresh")}
            </Button>
            <Button variant="light" size="xs" onClick={() => void logout()}>
              {t("shell.logout")}
            </Button>
          </Group>
        </Group>
      </MantineShell.Header>
      {isAdmin && (
        <MantineShell.Navbar p="xs">
          {ADMIN_NAV.map((item) => (
            <NavLink
              key={item.to}
              component={Link}
              to={item.to}
              label={t(item.label)}
              active={location.pathname.startsWith(item.to)}
            />
          ))}
        </MantineShell.Navbar>
      )}
      <MantineShell.Main>
        <Outlet />
      </MantineShell.Main>
    </MantineShell>
  );
}
