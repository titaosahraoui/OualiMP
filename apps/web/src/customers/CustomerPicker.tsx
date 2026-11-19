import { Select } from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useCustomerSearch, type Customer } from "./queries";

const label = (c: Customer) => (c.phone ? `${c.display_name} — ${c.phone}` : c.display_name);

/** Searchable Customer selector (min 2 characters, debounced 250 ms). `value` is the Customer id. */
export function CustomerPicker({
  value,
  onChange,
  label: fieldLabel,
  error,
  initial,
}: {
  /** A Customer to show as already chosen (e.g. from a link), so its label is known before any search. */
  initial?: Customer | null;
  value: string | null;
  onChange: (id: string | null, customer: Customer | null) => void;
  label?: string;
  error?: string;
}) {
  const { t } = useTranslation();
  const [text, setText] = useState("");
  const [selected, setSelected] = useState<Customer | null>(null);
  const [q] = useDebouncedValue(text.trim(), 250);
  const found = useCustomerSearch(q, { enabled: q.length >= 2 });

  // Keep the chosen Customer in the options so its label survives a new search.
  const customers = new Map<string, Customer>();
  if (initial) customers.set(initial.id, initial);
  if (selected) customers.set(selected.id, selected);
  for (const c of found.data ?? []) customers.set(c.id, c);

  return (
    <Select
      label={fieldLabel ?? t("customers.search")}
      placeholder={t("customers.pickerPlaceholder")}
      searchable
      clearable
      error={error}
      data={[...customers.values()].map((c) => ({ value: c.id, label: label(c) }))}
      filter={({ options }) => options}
      value={value}
      onSearchChange={setText}
      nothingFoundMessage={q.length < 2 ? t("customers.pickerTyping") : t("customers.pickerNothing")}
      onChange={(id) => {
        const customer = id ? (customers.get(id) ?? null) : null;
        setSelected(customer);
        onChange(id, customer);
      }}
    />
  );
}
