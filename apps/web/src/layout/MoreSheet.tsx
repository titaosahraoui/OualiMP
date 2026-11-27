import { Box, Drawer, NavLink, Stack, Text, type DrawerProps } from "@mantine/core";
import type { MouseEvent, ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import type { NavSection } from "./nav";
import { useViewTransition } from "./useViewTransition";

type Props = {
  opened: boolean;
  onClose: () => void;
  sections: NavSection[];
  /** Extra controls (refresh, theme, logout, later the notifications switch), shown under the links. */
  children?: ReactNode;
  activeTo?: string;
  badge?: (item: NavSection["items"][number]) => ReactNode;
};

/** The phone's full menu: a bottom sheet with the sidebar's sections and links. Tapping a link closes it. */
export function MoreSheet({ opened, onClose, sections, children, activeTo, badge }: Props) {
  const { t } = useTranslation();
  const { go } = useViewTransition();
  const styles: DrawerProps["styles"] = {
    content: { borderTopLeftRadius: "var(--mantine-radius-lg)", borderTopRightRadius: "var(--mantine-radius-lg)", maxHeight: "85dvh" },
    body: { paddingBottom: "calc(var(--safe-bottom) + var(--mantine-spacing-md))" },
  };
  return (
    <Drawer
      opened={opened}
      onClose={onClose}
      position="bottom"
      size="auto"
      radius="lg"
      withCloseButton={false}
      styles={styles}
    >
      <Box className="sheet-handle" aria-hidden />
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
                  rightSection={badge?.(item)}
                  active={item.to === activeTo}
                  variant="light"
                  fw={500}
                  py={10}
                  onClick={(e: MouseEvent<HTMLElement>) => {
                    onClose();
                    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
                    e.preventDefault();
                    go(item.to);
                  }}
                />
              ))}
            </Stack>
          </Box>
        ))}
        {children}
      </Stack>
    </Drawer>
  );
}
