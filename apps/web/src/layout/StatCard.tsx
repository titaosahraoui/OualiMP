import { Paper, Text } from "@mantine/core";

/** One figure with its label, read at a glance (cash closing, waiting confirmations, today's exits). */
export function StatCard({
  label,
  value,
  color,
  hint,
  testId,
}: {
  label: string;
  value: string;
  /** A Mantine color (e.g. "red", "teal") for the value. */
  color?: string;
  hint?: string;
  testId?: string;
}) {
  return (
    <Paper withBorder p="md" role="group" aria-label={label}>
      <Text size="xs" fw={600} c="dimmed" tt="uppercase" lts="0.04em">
        {label}
      </Text>
      <Text fz={26} fw={700} lh={1.25} mt={4} c={color} data-testid={testId}>
        {value}
      </Text>
      {hint && (
        <Text size="xs" c="dimmed" mt={2}>
          {hint}
        </Text>
      )}
    </Paper>
  );
}
