import { Alert, Anchor, Badge, Button, Group, Stack, Switch, Table, Text, TextInput, Title } from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";

import { errorMessage } from "../api/errors";
import { CustomerForm } from "./CustomerForm";
import { OccasionalBadge } from "./OccasionalBadge";
import { errorText, useCustomerPages } from "./queries";
import { TableScroll } from "../ui/TableScroll";

export function CustomersPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const [q] = useDebouncedValue(text.trim(), 250);
  const [creating, setCreating] = useState(false);
  const [occasionalOnly, setOccasionalOnly] = useState(false);
  const customers = useCustomerPages(q, {
    includeInactive: true,
    occasional: occasionalOnly ? "only" : "exclude",
    enabled: q.length === 0 || q.length >= 2,
  });
  const rows = customers.data?.pages.flatMap((p) => p.items) ?? [];

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>{t("customers.title")}</Title>
        <Button onClick={() => setCreating(true)}>{t("customers.new")}</Button>
      </Group>
      <TextInput
        label={t("customers.search")}
        description={t("customers.searchHelp")}
        type="search"
        enterKeyHint="search"
        value={text}
        onChange={(e) => setText(e.currentTarget.value)}
        data-autofocus
      />
      <Switch
        label={t("customers.occasional.filter")}
        checked={occasionalOnly}
        onChange={(e) => setOccasionalOnly(e.currentTarget.checked)}
      />
      {customers.isError && (
        <Alert color="red" role="alert">
          {errorText(customers.error, errorMessage)}
        </Alert>
      )}
      {customers.isSuccess && rows.length === 0 && <Text c="dimmed">{t("customers.empty")}</Text>}
      {rows.length > 0 && (
        <TableScroll minWidth={640}>
          <Table striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("customers.name")}</Table.Th>
                <Table.Th>{t("customers.kind")}</Table.Th>
                <Table.Th>{t("customers.phone")}</Table.Th>
                <Table.Th>{t("customers.nif")}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((c) => (
                <Table.Tr key={c.id}>
                  <Table.Td>
                    <Group gap="xs" wrap="nowrap">
                      <Anchor component={Link} to={`/customers/${c.id}`}>
                        {c.display_name}
                      </Anchor>
                      {c.legacy_number && (
                        <Text size="xs" c="dimmed" title={t("customers.legacyNumber")}>
                          {c.legacy_number}
                        </Text>
                      )}
                      {!c.active && (
                        <Badge color="gray" variant="light">
                          {t("customers.inactive")}
                        </Badge>
                      )}
                      <OccasionalBadge show={c.occasional} />
                    </Group>
                  </Table.Td>
                  <Table.Td>{t(`customers.${c.kind}`)}</Table.Td>
                  <Table.Td>{c.phone ?? "—"}</Table.Td>
                  <Table.Td>{c.nif ?? "—"}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </TableScroll>
      )}
      {customers.hasNextPage && (
        <Button variant="light" onClick={() => customers.fetchNextPage()} loading={customers.isFetchingNextPage}>
          {t("customers.loadMore")}
        </Button>
      )}
      {creating && (
        <CustomerForm onClose={() => setCreating(false)} onSaved={(c) => navigate(`/customers/${c.id}`)} />
      )}
    </Stack>
  );
}
