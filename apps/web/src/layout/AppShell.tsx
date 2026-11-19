import {
  ActionIcon,
  Avatar,
  Box,
  Burger,
  Button,
  Group,
  AppShell as MantineShell,
  NavLink,
  ScrollArea,
  Stack,
  Text,
  ThemeIcon,
  Title,
  Tooltip,
  useComputedColorScheme,
  useMantineColorScheme,
} from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { IconBuildingFactory, IconLogout, IconMoon, IconRefresh, IconSun } from "../icons";
import { useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link, Outlet, useLocation } from "react-router-dom";

import { useAuth } from "../auth/AuthProvider";
import { navSectionsFor } from "./nav";
import "./shell.css";

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  return ((parts[0]?.[0] ?? "") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

function ColorSchemeToggle() {
  const { t } = useTranslation();
  const { setColorScheme } = useMantineColorScheme();
  const dark = useComputedColorScheme("light", { getInitialValueInEffect: true }) === "dark";
  const label = dark ? t("shell.lightMode") : t("shell.darkMode");
  return (
    <Tooltip label={label}>
      <ActionIcon variant="default" size="lg" aria-label={label} onClick={() => setColorScheme(dark ? "light" : "dark")}>
        {dark ? <IconSun size={18} stroke={1.6} /> : <IconMoon size={18} stroke={1.6} />}
      </ActionIcon>
    </Tooltip>
  );
}

export function AppShell() {
  const { t } = useTranslation();
  const { user, logout } = useAuth();
  const queryClient = useQueryClient();
  const location = useLocation();
  const [opened, { toggle, close }] = useDisclosure();
  const sections = user ? navSectionsFor(user.role) : [];
  const items = sections.flatMap((s) => s.items);
  const hasMenu = items.length > 0;
  // The most specific entry wins, so "/cash/deposits/new" does not also light up "/cash/deposits".
  const activeTo = items
    .map((i) => i.to)
    .filter((to) => location.pathname === to || location.pathname.startsWith(`${to}/`))
    .sort((a, b) => b.length - a.length)[0];

  return (
    <MantineShell
      header={{ height: 60 }}
      navbar={hasMenu ? { width: 250, breakpoint: "sm", collapsed: { mobile: !opened } } : undefined}
      padding="lg"
    >
      <MantineShell.Header className="shell-header">
        <Group h="100%" px="md" justify="space-between" wrap="nowrap">
          <Group gap="sm" wrap="nowrap">
            {hasMenu && (
              <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" aria-label={t("shell.menu")} />
            )}
            <ThemeIcon size={34} radius="md" variant="gradient" gradient={{ from: "indigo.7", to: "indigo.4", deg: 135 }}>
              <IconBuildingFactory size={20} stroke={1.8} />
            </ThemeIcon>
            <Title order={3} fz="lg" fw={700}>
              {t("app.name")}
            </Title>
          </Group>
          <Group gap="xs" wrap="nowrap">
            {user && !hasMenu && (
              <Text size="sm" c="dimmed" visibleFrom="sm">
                {user.full_name} · {t(`roles.${user.role}`)}
              </Text>
            )}
            <Tooltip label={t("shell.refresh")}>
              <ActionIcon
                variant="default"
                size="lg"
                aria-label={t("shell.refresh")}
                onClick={() => queryClient.invalidateQueries()}
              >
                <IconRefresh size={18} stroke={1.6} />
              </ActionIcon>
            </Tooltip>
            <ColorSchemeToggle />
            {/* One button, so its name is stable; on phones only the icon shows. */}
            <Button variant="default" px="sm" aria-label={t("shell.logout")} onClick={() => void logout()}>
              <IconLogout size={16} stroke={1.6} />
              <Box component="span" ml={8} visibleFrom="sm">
                {t("shell.logout")}
              </Box>
            </Button>
          </Group>
        </Group>
      </MantineShell.Header>
      {hasMenu && (
        <MantineShell.Navbar className="shell-navbar">
          <MantineShell.Section grow component={ScrollArea} px="sm" py="md">
            <Stack gap="md">
              {sections.map((section, i) => (
                <Box key={section.label ?? i}>
                  {section.label && (
                    <Text size="xs" fw={600} c="dimmed" tt="uppercase" lts="0.06em" px="sm" mb={4}>
                      {t(section.label)}
                    </Text>
                  )}
                  <Stack gap={1}>
                    {section.items.map((item) => (
                      <NavLink
                        key={item.to}
                        component={Link}
                        to={item.to}
                        label={t(item.label)}
                        leftSection={<item.icon size={18} stroke={1.6} />}
                        active={item.to === activeTo}
                        variant="light"
                        fw={500}
                        py={7}
                        onClick={close}
                      />
                    ))}
                  </Stack>
                </Box>
              ))}
            </Stack>
          </MantineShell.Section>
          {user && (
            <MantineShell.Section className="shell-user" p="md">
              <Group gap="sm" wrap="nowrap">
                <Avatar color="indigo" radius="xl">
                  {initials(user.full_name)}
                </Avatar>
                <Box miw={0}>
                  <Text size="sm" fw={600} truncate>
                    {user.full_name}
                  </Text>
                  <Text size="xs" c="dimmed" truncate>
                    {t(`roles.${user.role}`)}
                  </Text>
                </Box>
              </Group>
            </MantineShell.Section>
          )}
        </MantineShell.Navbar>
      )}
      <MantineShell.Main className="shell-main">
        <Outlet />
      </MantineShell.Main>
    </MantineShell>
  );
}
