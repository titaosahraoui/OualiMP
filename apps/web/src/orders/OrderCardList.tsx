import { Anchor, Card, Group, Stack, Text } from "@mantine/core";
import { Link } from "react-router-dom";

import { formatDateTime, formatDzd, formatM3 } from "../format";
import type { useOrders } from "./queries";
import { displayStatus, StatusBadge } from "./StatusBadge";

export type OrderListItem = NonNullable<ReturnType<typeof useOrders>["data"]>[number];

/** The Orders list on a phone: one card per Order, readable without scrolling sideways. */
export function OrderCardList({ orders }: { orders: OrderListItem[] }) {
  return (
    <Stack gap="xs">
      {orders.map((o) => (
        <Card key={o.id} component="article" withBorder padding="sm">
          <Group justify="space-between" wrap="nowrap" gap="xs">
            <Anchor component={Link} to={`/orders/${o.id}`} fw={600} style={{ whiteSpace: "nowrap" }}>
              {o.number}
            </Anchor>
            <StatusBadge status={displayStatus(o)} />
          </Group>
          <Text size="sm" mt={4}>
            {o.customer_name ?? o.internal_recipient} · {o.product.code}
          </Text>
          <Group justify="space-between" gap="xs" mt={2}>
            <Text size="sm">
              {formatM3(o.quantity_m3)}
              {o.total_ttc === null ? "" : ` · ${formatDzd(o.total_ttc)}`}
            </Text>
            <Text size="xs" c="dimmed">
              {o.plant.code} · {formatDateTime(o.created_at)}
            </Text>
          </Group>
        </Card>
      ))}
    </Stack>
  );
}
