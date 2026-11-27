import { Group, Text } from "@mantine/core";
import type { ReactNode } from "react";

/** One label/value pair inside a phone card: the label dimmed on the left, the value on the right. */
export function CardField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Group justify="space-between" align="baseline" wrap="nowrap" gap="xs">
      <Text size="sm" c="dimmed">
        {label}
      </Text>
      <Text size="sm" component="div" ta="right">
        {children}
      </Text>
    </Group>
  );
}
