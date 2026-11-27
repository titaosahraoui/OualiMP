import { Alert, Button, Group, SegmentedControl, Stack, Text, TextInput } from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { useTranslation } from "react-i18next";

import { useCustomerSearch, type Customer } from "../customers/queries";

export type WalkIn = { kind: "individual" | "business"; name: string; phone: string };

const digits = (phone: string) => phone.replace(/[\s.\-]/g, "");

/** The `walk_in` part of an Order body, or null while the name is missing. */
export function walkInBody(w: WalkIn) {
  const name = w.name.trim();
  if (!name) return null;
  const phone = w.phone.trim() || null;
  return w.kind === "business" ? { kind: w.kind, company_name: name, phone } : { kind: w.kind, name, phone };
}

/** Name, type and phone of a Walk-in Customer. A known phone is looked up (Walk-ins included): a registered
 * Customer is offered instead, a returning Walk-in gets the suggestion to register them. */
export function WalkInFields({
  value,
  onChange,
  onPickCustomer,
}: {
  value: WalkIn;
  onChange: (v: WalkIn) => void;
  onPickCustomer: (c: Customer) => void;
}) {
  const { t } = useTranslation();
  const [phone] = useDebouncedValue(digits(value.phone), 250);
  const lookup = phone.length >= 9;
  const found = useCustomerSearch(phone, { occasional: "include", enabled: lookup });
  const match = lookup ? (found.data ?? []).find((c) => c.phone === phone && c.active) : undefined;

  return (
    <Stack gap="sm">
      <div>
        <Text size="sm" fw={500} mb={4}>
          {t("orders.walkIn.kind")}
        </Text>
        <SegmentedControl
          fullWidth
          value={value.kind}
          onChange={(k) => onChange({ ...value, kind: k as WalkIn["kind"] })}
          data={[
            { value: "individual", label: t("orders.walkIn.kindIndividual") },
            { value: "business", label: t("orders.walkIn.kindBusiness") },
          ]}
        />
      </div>
      <TextInput
        label={value.kind === "business" ? t("orders.walkIn.companyName") : t("orders.walkIn.name")}
        value={value.name}
        onChange={(e) => onChange({ ...value, name: e.currentTarget.value })}
      />
      <TextInput
        label={t("orders.walkIn.phone")}
        description={t("orders.walkIn.phoneHint")}
        inputMode="tel"
        autoComplete="tel"
        value={value.phone}
        onChange={(e) => onChange({ ...value, phone: e.currentTarget.value })}
      />
      {match && !match.occasional && (
        <Alert color="orange" p="xs">
          <Group justify="space-between" gap="xs">
            <Text size="sm">{t("orders.walkIn.phoneIsCustomer", { name: match.display_name })}</Text>
            <Button size="xs" variant="light" onClick={() => onPickCustomer(match)}>
              {t("orders.walkIn.pickCustomer")}
            </Button>
          </Group>
        </Alert>
      )}
      {match && match.occasional && (
        <Alert color="blue" p="xs">
          <Text size="sm">{t("orders.walkIn.returning", { name: match.display_name })}</Text>
        </Alert>
      )}
    </Stack>
  );
}
