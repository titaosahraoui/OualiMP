import { Card, Group, Text } from "@mantine/core";
import { Link } from "react-router-dom";

/**
 * One item of a role's to-do list: what is waiting and how many, as a link to the list holding it.
 * A `count` of null means it could not be loaded: it reads "—", never a reassuring 0.
 */
export function TaskCard({
  label,
  count,
  to,
  tone = "neutral",
}: {
  label: string;
  count: number | string | null;
  to: string;
  tone?: "attention" | "neutral";
}) {
  const attention = tone === "attention" && count !== null && count !== 0;
  return (
    <Card component={Link} to={to} withBorder padding="md" className="task-card">
      <Group justify="space-between" wrap="nowrap" gap="sm">
        <Text size="sm" fw={500}>
          {label}
        </Text>
        <Text fz={28} fw={700} lh={1} c={attention ? "orange.7" : undefined}>
          {count ?? "—"}
        </Text>
      </Group>
    </Card>
  );
}
