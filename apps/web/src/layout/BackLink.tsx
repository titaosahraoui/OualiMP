import { Anchor, Group } from "@mantine/core";
import { Link } from "react-router-dom";

import { IconChevronLeft } from "../icons";

/** A way back to the list a detail page was opened from. Hidden when the page is printed. */
export function BackLink({ to, label }: { to: string; label: string }) {
  return (
    <Anchor component={Link} to={to} size="sm" className="no-print" w="fit-content">
      <Group gap={4} wrap="nowrap">
        <IconChevronLeft size={16} stroke={1.8} aria-hidden />
        {label}
      </Group>
    </Anchor>
  );
}
