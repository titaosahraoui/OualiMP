import { Select, SimpleGrid, TextInput } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { useWilayas } from "./queries";

export type Place = { wilaya: number | null; daira: string | null; commune: number | null; detail: string };

export const NO_PLACE: Place = { wilaya: null, daira: null, commune: null, detail: "" };

/** Wilaya > Daïra > Commune, each list narrowed by the level above, plus a free site detail.
 * Choosing a level clears the levels below it. */
export function DestinationPicker({ value, onChange }: { value: Place; onChange: (p: Place) => void }) {
  const { t } = useTranslation();
  const wilayas = useWilayas().data ?? [];
  const wilaya = wilayas.find((w) => w.code === value.wilaya);
  const daira = wilaya?.dairas.find((d) => d.name === value.daira);

  return (
    <>
      <SimpleGrid cols={{ base: 1, sm: 3 }}>
        <Select
          label={t("orders.place.wilaya")}
          searchable
          value={value.wilaya === null ? null : String(value.wilaya)}
          data={wilayas.map((w) => ({ value: String(w.code), label: `${String(w.code).padStart(2, "0")} — ${w.name}` }))}
          onChange={(v) => onChange({ ...value, wilaya: v === null ? null : Number(v), daira: null, commune: null })}
        />
        <Select
          label={t("orders.place.daira")}
          searchable
          disabled={!wilaya}
          value={value.daira}
          data={(wilaya?.dairas ?? []).map((d) => d.name)}
          onChange={(v) => onChange({ ...value, daira: v, commune: null })}
        />
        <Select
          label={t("orders.place.commune")}
          searchable
          disabled={!daira}
          value={value.commune === null ? null : String(value.commune)}
          data={(daira?.communes ?? []).map((c) => ({ value: String(c.code), label: c.name }))}
          onChange={(v) => onChange({ ...value, commune: v === null ? null : Number(v) })}
        />
      </SimpleGrid>
      <TextInput
        label={t("orders.place.detail")}
        maxLength={120}
        value={value.detail}
        onChange={(e) => onChange({ ...value, detail: e.currentTarget.value })}
      />
    </>
  );
}
