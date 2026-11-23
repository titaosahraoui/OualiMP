import { Alert, Anchor, Badge, Button, Group, Stack, Switch, Table, Text, TextInput, Title } from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";

import { errorMessage } from "../api/errors";
import { formatDzd } from "../format";
import { CustomerForm } from "./CustomerForm";
import { OccasionalBadge } from "./OccasionalBadge";
import { errorText, useCustomerSearch } from "./queries";

export function CustomersPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const [q] = useDebouncedValue(text.trim(), 250);
  const [creating, setCreating] = useState(false);
  const [occasionalOnly, setOccasionalOnly] = useState(false);
  const customers = useCustomerSearch(q, {
    includeInactive: true,
    occasional: occasionalOnly ? "only" : "exclude",
    enabled: q.length === 0 || q.length >= 2,
  });

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>{t("customers.title")}</Title>
        <Button onClick={() => setCreating(true)}>{t("customers.new")}</Button>
      </Group>
      <TextInput
        label={t("customers.search")}
        description={t("customers.searchHelp")}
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
      {customers.isSuccess && customers.data.length === 0 && <Text c="dimmed">{t("customers.empty")}</Text>}
      {customers.data && customers.data.length > 0 && (
        <Table.ScrollContainer minWidth={640}>
          <Table striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("customers.name")}</Table.Th>
                <Table.Th>{t("customers.kind")}</Table.Th>
                <Table.Th>{t("customers.phone")}</Table.Th>
                <Table.Th>{t("customers.nif")}</Table.Th>
                <Table.Th>{t("customers.creditLimit")}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {customers.data.map((c) => (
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
                  <Table.Td>{formatDzd(c.credit_limit)}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      {creating && (
        <CustomerForm onClose={() => setCreating(false)} onSaved={(c) => navigate(`/customers/${c.id}`)} />
      )}
    </Stack>
  );
}
