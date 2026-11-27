import {
  ActionIcon,
  Avatar,
  Badge,
  Box,
  Burger,
  Button,
  Collapse,
  Group,
  Image,
  AppShell as MantineShell,
  NavLink,
  ScrollArea,
  Stack,
  Text,
  Title,
  Tooltip,
  UnstyledButton,
  useComputedColorScheme,
  useMantineColorScheme,
} from "@mantine/core";
import { useDisclosure, useMediaQuery } from "@mantine/hooks";
import { IconChevronRight, IconLogout, IconMoon, IconRefresh, IconSun } from "../icons";
import { useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link, Outlet, useLocation } from "react-router-dom";

import markDark from "../assets/ouali-mark-dark.png";
import markLight from "../assets/ouali-mark-light.png";
import { useApprovalsCount } from "../approvals/useApprovalsCount";
import { useAuth } from "../auth/AuthProvider";
import { NotificationsSwitch } from "../notifications/NotificationsSwitch";
import { useAppBadge } from "../notifications/useAppBadge";
import { OfflineBanner } from "../offline/OfflineBanner";
import { OfflineScreen } from "../offline/OfflineScreen";
import { useHasDataFor, useNothingToShow } from "../offline/useNothingToShow";
import { retryNow, useOfflineProbe } from "../offline/probe";
import { useOnline } from "../offline/useOnline";
import { ApprovalsBadge } from "./ApprovalsBadge";
import { MoreSheet } from "./MoreSheet";
import { COLLAPSE_FROM, navSectionsFor, tabsFor, type NavItem } from "./nav";
import { TabBar } from "./TabBar";
import { useNewInCashQueue } from "./useNewInCashQueue";
import { useOpenSections } from "./useOpenSections";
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
      <ActionIcon
        variant="default"
        size="lg"
        aria-label={label}
        onClick={() => setColorScheme(dark ? "light" : "dark")}
      >
        {dark ? <IconSun size={18} stroke={1.6} /> : <IconMoon size={18} stroke={1.6} />}
      </ActionIcon>
    </Tooltip>
  );
}

/** How many charges reached the Cashier's desk since they last opened Caisse; nothing once seen. */
function CashQueueBadge({ userId, viewing }: { userId: string; viewing: boolean }) {
  const count = useNewInCashQueue(userId, viewing);
  return count > 0 ? (
    <Badge size="sm" circle color="red" aria-label={String(count)}>
      {count}
    </Badge>
  ) : null;
}

/** Refresh, theme and logout, which the phone header leaves out; they live at the foot of the Plus sheet. */
function PhoneActions({ onDone }: { onDone: () => void }) {
  const { t } = useTranslation();
  const { logout } = useAuth();
  const queryClient = useQueryClient();
  const { setColorScheme } = useMantineColorScheme();
  const dark = useComputedColorScheme("light", { getInitialValueInEffect: true }) === "dark";
  return (
    <Stack gap="xs" className="sheet-actions">
      <Button
        variant="default"
        leftSection={<IconRefresh size={16} stroke={1.6} />}
        onClick={() => {
          void queryClient.invalidateQueries();
          onDone();
        }}
      >
        {t("shell.refresh")}
      </Button>
      <Button
        variant="default"
        leftSection={dark ? <IconSun size={16} stroke={1.6} /> : <IconMoon size={16} stroke={1.6} />}
        onClick={() => setColorScheme(dark ? "light" : "dark")}
      >
        {dark ? t("shell.lightMode") : t("shell.darkMode")}
      </Button>
      <Button variant="default" leftSection={<IconLogout size={16} stroke={1.6} />} onClick={() => void logout()}>
        {t("shell.logout")}
      </Button>
    </Stack>
  );
}

export function AppShell() {
  const { t } = useTranslation();
  const { user, logout } = useAuth();
  const queryClient = useQueryClient();
  const location = useLocation();
  const online = useOnline();
  useOfflineProbe();
  // Only the Admin has an À valider inbox; the Home Screen badge mirrors the nav badge.
  useAppBadge(useApprovalsCount(user?.role === "admin"));
  const nothingToShow = useNothingToShow();
  const dashboardHasData = useHasDataFor("dashboard");
  // The dashboard keeps its own saved-data view offline; every other page without data gets the retry screen.
  const onDashboard = location.pathname === "/admin/dashboard";
  const offlineScreen = !online && !onDashboard && nothingToShow;
  const [opened, { toggle, close }] = useDisclosure();
  const [moreOpened, more] = useDisclosure();
  const phone = useMediaQuery("(max-width: 48em)");
  const tabs = user ? tabsFor(user.role) : [];
  // Roles with tabs trade the sidebar and burger for a bottom tab bar on a phone.
  const tabbed = !!phone && tabs.length > 0;
  const sections = user ? navSectionsFor(user.role) : [];
  const items = sections.flatMap((s) => s.items);
  const hasMenu = items.length > 0 && !tabbed;
  // The most specific entry wins, so "/cash/deposits/new" does not also light up "/cash/deposits".
  const activeTo = items
    .map((i) => i.to)
    .filter((to) => location.pathname === to || location.pathname.startsWith(`${to}/`))
    .sort((a, b) => b.length - a.length)[0];
  const tabActive = location.pathname === "/" ? "/" : activeTo;
  const sectionState = useOpenSections(user?.id ?? "", sections, activeTo);
  const collapsible = sections.filter((s) => s.label).length >= COLLAPSE_FROM;

  const links = (list: NavItem[]) => (
    <Stack gap={1}>
      {list.map((item) => (
        <NavLink
          key={item.to}
          component={Link}
          to={item.to}
          label={t(item.label)}
          leftSection={<item.icon size={18} stroke={1.6} />}
          rightSection={
            item.badge === "approvals" ? (
              <ApprovalsBadge />
            ) : item.badge === "cashQueue" && user ? (
              <CashQueueBadge userId={user.id} viewing={item.to === activeTo} />
            ) : undefined
          }
          active={item.to === activeTo}
          variant="light"
          fw={500}
          py={7}
          onClick={close}
        />
      ))}
    </Stack>
  );

  return (
    <MantineShell
      // On a phone each page carries its own large title, so the header is a compact iOS-height bar with the brand.
      header={{ height: tabbed ? "calc(44px + var(--safe-top))" : 60 }}
      navbar={hasMenu ? { width: 250, breakpoint: "sm", collapsed: { mobile: !opened } } : undefined}
      padding="lg"
    >
      <MantineShell.Header className={tabbed ? "shell-header shell-header--phone" : "shell-header"}>
        <Group h="100%" px="md" justify="space-between" wrap="nowrap">
          <Group gap="sm" wrap="nowrap">
            {hasMenu && (
              <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" aria-label={t("shell.menu")} />
            )}
            <Image src={markLight} alt="" w={34} h={34} radius="md" darkHidden />
            <Image src={markDark} alt="" w={34} h={34} radius="md" lightHidden />
            <Title order={3} fz="lg" fw={700}>
              {t("app.name")}
            </Title>
          </Group>
          {!tabbed && (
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
          )}
        </Group>
      </MantineShell.Header>
      {hasMenu && (
        <MantineShell.Navbar className="shell-navbar">
          <MantineShell.Section grow component={ScrollArea} type="auto" px="sm" py="md">
            <Stack gap={collapsible ? "xs" : "md"}>
              {sections.map((section, i) => {
                if (!section.label) return <Box key={i}>{links(section.items)}</Box>;
                const title = (
                  <Text size="xs" fw={600} c="dimmed" tt="uppercase" lts="0.06em">
                    {t(section.label)}
                  </Text>
                );
                if (!collapsible) {
                  return (
                    <Box key={section.label}>
                      <Box px="sm" mb={4}>
                        {title}
                      </Box>
                      {links(section.items)}
                    </Box>
                  );
                }
                const open = sectionState.isOpen(section.label);
                return (
                  <Box key={section.label}>
                    <UnstyledButton
                      className="shell-section-toggle"
                      aria-expanded={open}
                      onClick={() => sectionState.toggle(section.label!)}
                      px="sm"
                      py={6}
                      w="100%"
                    >
                      <Group justify="space-between" wrap="nowrap">
                        {title}
                        <IconChevronRight
                          size={14}
                          stroke={1.8}
                          aria-hidden
                          style={{
                            transform: open ? "rotate(90deg)" : undefined,
                            transition: "transform 150ms ease",
                          }}
                        />
                      </Group>
                    </UnstyledButton>
                    <Collapse in={open}>{links(section.items)}</Collapse>
                  </Box>
                );
              })}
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
              {user.role === "admin" && (
                <Box mt="sm">
                  <NotificationsSwitch />
                </Box>
              )}
            </MantineShell.Section>
          )}
        </MantineShell.Navbar>
      )}
      <MantineShell.Main className="shell-main">
        {!online && (
          <Box mb="md" style={{ position: "sticky", top: "var(--app-shell-header-offset, 0px)", zIndex: 10 }}>
            <OfflineBanner
              onRetry={
                offlineScreen || (onDashboard && !dashboardHasData)
                  ? undefined // the screen below (or the dashboard's own) has its Réessayer
                  : () => retryNow(queryClient)
              }
            />
          </Box>
        )}
        {offlineScreen && <OfflineScreen onRetry={() => retryNow(queryClient)} />}
        {/* Hidden, not unmounted: the page keeps its queries active, so Réessayer has something to refetch. */}
        <Box display={offlineScreen ? "none" : undefined}>
          {/* Keyed by path, so each screen fades in. */}
          <div key={location.pathname} className="screen-enter">
            <Outlet />
          </div>
        </Box>
      </MantineShell.Main>
      {tabbed && (
        <>
          <TabBar tabs={tabs} activeTo={tabActive} onMore={more.open} />
          <MoreSheet
            opened={moreOpened}
            onClose={more.close}
            sections={sections}
            activeTo={activeTo}
            badge={(item) => (item.badge === "approvals" ? <ApprovalsBadge /> : undefined)}
          >
            {user?.role === "admin" && (
              <Box px="sm">
                <NotificationsSwitch />
              </Box>
            )}
            <PhoneActions onDone={more.close} />
          </MoreSheet>
        </>
      )}
    </MantineShell>
  );
}
