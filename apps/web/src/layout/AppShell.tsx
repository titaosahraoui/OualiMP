import { AppShell as MantineShell, Burger, Button, Group, NavLink, Text, Title } from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link, Outlet, useLocation } from "react-router-dom";

import { useAuth } from "../auth/AuthProvider";
import { navFor } from "./nav";

export function AppShell() {
  const { t } = useTranslation();
  const { user, logout } = useAuth();
  const queryClient = useQueryClient();
  const location = useLocation();
  const [opened, { toggle, close }] = useDisclosure();
  const items = user ? navFor(user.role) : [];
  const hasMenu = items.length > 0;
  // The most specific entry wins, so "/cash/deposits/new" does not also light up "/cash/deposits".
  const activeTo = items
    .map((i) => i.to)
    .filter((to) => location.pathname === to || location.pathname.startsWith(`${to}/`))
    .sort((a, b) => b.length - a.length)[0];

  return (
    <MantineShell
      header={{ height: 56 }}
      navbar={hasMenu ? { width: 220, breakpoint: "sm", collapsed: { mobile: !opened } } : undefined}
      padding="md"
    >
      <MantineShell.Header>
        <Group h="100%" px="md" justify="space-between" wrap="nowrap">
          <Group gap="sm" wrap="nowrap">
            {hasMenu && (
              <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" aria-label={t("shell.menu")} />
            )}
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
      {hasMenu && (
        <MantineShell.Navbar p="xs">
          {items.map((item) => (
            <NavLink
              key={item.to}
              component={Link}
              to={item.to}
              label={t(item.label)}
              active={item.to === activeTo}
              onClick={close}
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
