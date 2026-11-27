import { Card, SimpleGrid, Skeleton, Stack } from "@mantine/core";

/** Heights follow the real content (a stat card is about 108px, a phone card about 96px) so nothing jumps on arrival. */
const STAT_CARD_H = 108;
const PHONE_CARD_H = 96;

/** The four figures at the top of the dashboard, in the same grid as the real ones. */
export function StatCardsSkeleton({ count = 4 }: { count?: number }) {
  return (
    <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }}>
      {Array.from({ length: count }, (_, i) => (
        <Skeleton key={i} data-testid="skeleton" height={STAT_CARD_H} radius="md" />
      ))}
    </SimpleGrid>
  );
}

/** A list of cards (phone) or table rows (desktop, pass a smaller `height`). */
export function CardListSkeleton({ rows = 3, height = PHONE_CARD_H }: { rows?: number; height?: number }) {
  return (
    <Stack gap="xs">
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} data-testid="skeleton" height={height} radius="md" />
      ))}
    </Stack>
  );
}

/** A detail page: a title line, then two blocks of content. */
export function DetailSkeleton() {
  return (
    <Stack>
      <Skeleton data-testid="skeleton" height={32} width="40%" radius="md" />
      <Card withBorder>
        <Stack gap="sm">
          <Skeleton data-testid="skeleton" height={20} width="60%" />
          <Skeleton data-testid="skeleton" height={20} width="45%" />
          <Skeleton data-testid="skeleton" height={20} width="55%" />
        </Stack>
      </Card>
      <Skeleton data-testid="skeleton" height={220} radius="md" />
    </Stack>
  );
}
