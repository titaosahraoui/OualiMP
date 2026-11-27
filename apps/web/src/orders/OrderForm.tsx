import {
  Alert,
  Button,
  Card,
  Grid,
  Group,
  SegmentedControl,
  Select,
  SimpleGrid,
  Stack,
  Switch,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { useState, type FormEvent, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";

import { ApiError, errorMessage } from "../api/errors";
import { toCents } from "../cash/cents";
import { CustomerAccountSummary } from "../customers/CustomerAccountSummary";
import { CustomerPicker } from "../customers/CustomerPicker";
import type { Customer } from "../customers/queries";
import { formatDzd, formatPct, looksLikeGroupedThousands } from "../format";
import { DestinationPicker, NO_PLACE, type Place } from "../geo/DestinationPicker";
import { discountOverCeiling } from "./ceiling";
import { parseDiscount, parseKm, parseQuantity } from "./parse";
import { DeliverySuggestionCard } from "./DeliverySuggestionCard";
import { QuoteCard } from "./QuoteCard";
import {
  useCreateOrder,
  useCurrentPriceList,
  useMyCeiling,
  useMyPlants,
  useQuote,
  type OrderBody,
  type OrderKind,
} from "./queries";
import { WalkInFields, walkInBody, type WalkIn } from "./WalkInFields";
import "./orderForm.css";

const NONE = "";

function codeOf(error: unknown): string | null {
  if (!error) return null;
  return error instanceof ApiError ? error.code : "network";
}

/** The API's total against the account's balance: a hint only, the cash desk decides. */
function overBalance(totalTtc: string | null, available: string): boolean {
  if (totalTtc === null) return false;
  const total = toCents(totalTtc);
  const room = toCents(available);
  return total !== null && room !== null && total > room;
}

function FormSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card>
      <Stack gap="sm">
        <Text fw={600}>{title}</Text>
        {children}
      </Stack>
    </Card>
  );
}

export function OrderForm() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { plants } = useMyPlants();

  const [chosenPlant, setChosenPlant] = useState<string | null>(null);
  const [kind, setKind] = useState<OrderKind>("sale");
  const [customerId, setCustomerId] = useState<string | null>(null);
  const [pickedCustomer, setPickedCustomer] = useState<Customer | null>(null);
  const [walkInMode, setWalkInMode] = useState(false);
  const [walkIn, setWalkIn] = useState<WalkIn>({ kind: "individual", name: "", phone: "" });
  const [recipient, setRecipient] = useState("");
  const [place, setPlace] = useState<Place>(NO_PLACE);
  const [productId, setProductId] = useState<string | null>(null);
  const [admixtureId, setAdmixtureId] = useState<string | null>(null);
  const [collected, setCollected] = useState(false);
  const [withPump, setWithPump] = useState(false);
  const [pumpId, setPumpId] = useState<string | null>(null);
  const [km, setKm] = useState("");
  const [quantity, setQuantity] = useState("");
  const [discount, setDiscount] = useState("");

  const plantId = chosenPlant ?? (plants.length === 1 ? plants[0].id : null);
  const ceilingQuery = useMyCeiling();
  const ceiling = ceilingQuery.data;
  const priceList = useCurrentPriceList(plantId);
  const products = priceList.data?.products ?? [];
  const admixtures = priceList.data?.admixtures ?? [];
  const product = products.find((p) => p.product_id === productId) ?? null;
  const admixture = admixtures.find((a) => a.admixture_id === admixtureId) ?? null;

  const kmShown = !collected || withPump;
  const kmValue = kmShown ? parseKm(km) : 0;
  const quantityValue = parseQuantity(quantity);
  // A role whose ceiling is 0 may grant no discount (a Manager changes it on the Order): no field at all.
  const canDiscount = ceiling !== undefined && (ceiling.discount_max_pct === null || Number(ceiling.discount_max_pct) > 0);
  const discountValue = kind === "sale" && canDiscount ? parseDiscount(discount) : "0.00";
  // Known here from the role's ceiling, so the Agent fixes it on the field instead of hearing it from the server.
  const overCeiling = kind === "sale" && discountOverCeiling(discountValue, ceiling?.discount_max_pct);
  const discountError =
    discountValue === null
      ? t("orders.discountInvalid")
      : overCeiling
        ? t("orders.discountAboveCeiling", { max: formatPct(ceiling!.discount_max_pct!) })
        : undefined;

  const quantityError = !quantity.trim() || quantityValue
    ? undefined
    : looksLikeGroupedThousands(quantity)
      ? t("orders.quantityAmbiguous")
      : t("orders.quantityInvalid");

  const walkInParty = kind === "sale" && walkInMode ? walkInBody(walkIn) : null;
  // Only the fields that belong to the chosen type are sent.
  const body: OrderBody | null =
    plantId && product && place.commune !== null && quantityValue && kmValue !== null && discountValue !== null && !overCeiling &&
    (kind === "sale" ? (walkInMode ? walkInParty !== null : customerId !== null) : recipient.trim() !== "")
      ? {
          plant_id: plantId,
          kind,
          ...(kind === "sale"
            ? walkInMode
              ? { customer_id: null, walk_in: walkInParty, discount_pct: discountValue }
              : { customer_id: customerId, discount_pct: discountValue }
            : { internal_recipient: recipient.trim() }),
          commune_code: place.commune,
          destination: place.detail.trim() || null,
          km: kmValue,
          product_id: product.product_id,
          admixture_id: admixture?.admixture_id ?? null,
          with_pump: withPump,
          ...(withPump && pumpId ? { pump_vehicle_id: pumpId } : {}),
          collected,
          quantity_m3: quantityValue,
        }
      : null;

  const quote = useQuote(kind === "sale" ? body : null);
  const create = useCreateOrder();
  const code = codeOf(create.error) ?? (kind === "sale" ? codeOf(quote.error) : null);
  const shownQuote = kind === "sale" && body !== null ? (quote.data ?? null) : null;
  const quoteLoading = body !== null && (quote.isSettling || quote.isFetching || quote.isPlaceholderData);

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!body || create.isPending) return;
    create.mutate(body, { onSuccess: (order) => navigate(`/orders/${order.id}`) });
  }

  return (
    <form onSubmit={onSubmit}>
      <Stack>
        <Title order={2}>{t("orders.newTitle")}</Title>
        {code && (
          <Alert color="red" role="alert">
            {errorMessage(code)}
          </Alert>
        )}
        <Grid gutter="lg" align="flex-start">
          <Grid.Col span={{ base: 12, md: 7 }}>
            <Stack>
              <FormSection title={t("orders.sectionParty")}>
                <Select
                  label={t("orders.plant")}
                  allowDeselect={false}
                  value={plantId}
                  data={plants.map((p) => ({ value: p.id, label: `${p.code} — ${p.name}` }))}
                  onChange={(v) => {
                    setChosenPlant(v);
                    setPumpId(null);
                    setProductId(null);
                    setAdmixtureId(null);
                  }}
                />
                <div>
                  <Text size="sm" fw={500} mb={4}>
                    {t("orders.kind")}
                  </Text>
                  <SegmentedControl
                    fullWidth
                    value={kind}
                    onChange={(v) => setKind(v as OrderKind)}
                    data={(["sale", "internal"] as const).map((k) => ({ value: k, label: t(`orderKinds.${k}`) }))}
                  />
                </div>
                {kind === "sale" && walkInMode ? (
                  <>
                    <WalkInFields
                      value={walkIn}
                      onChange={setWalkIn}
                      onPickCustomer={(c) => {
                        setPickedCustomer(c);
                        setCustomerId(c.id);
                        setWalkInMode(false);
                      }}
                    />
                    <Button variant="subtle" size="compact-sm" ml="auto" onClick={() => setWalkInMode(false)}>
                      {t("orders.walkIn.back")}
                    </Button>
                  </>
                ) : kind === "sale" ? (
                  <>
                    <CustomerPicker
                      label={t("orders.customer")}
                      value={customerId}
                      initial={pickedCustomer}
                      onChange={(id) => setCustomerId(id)}
                    />
                    <Button variant="subtle" size="compact-sm" ml="auto" onClick={() => setWalkInMode(true)}>
                      {t("orders.walkIn.toggle")}
                    </Button>
                  </>
                ) : (
                  <TextInput label={t("orders.recipient")} value={recipient} onChange={(e) => setRecipient(e.currentTarget.value)} />
                )}
              </FormSection>
              <FormSection title={t("orders.sectionConcrete")}>
                {priceList.isSuccess && priceList.data === null && (
                  <Alert color="orange" role="alert">
                    {t("orders.noPriceList")}
                  </Alert>
                )}
                <SimpleGrid cols={{ base: 1, sm: 2 }}>
                  <Select
                    label={t("orders.product")}
                    value={productId}
                    disabled={products.length === 0}
                    data={products.map((p) => ({ value: p.product_id, label: `${p.code} — ${formatDzd(p.amount)}` }))}
                    onChange={setProductId}
                  />
                  <Select
                    label={t("orders.admixture")}
                    value={admixtureId ?? NONE}
                    disabled={products.length === 0}
                    allowDeselect={false}
                    data={[
                      { value: NONE, label: t("orders.noAdmixture") },
                      ...admixtures.map((a) => ({ value: a.admixture_id, label: `${a.name} — ${formatDzd(a.amount)}` })),
                    ]}
                    onChange={(v) => setAdmixtureId(v === NONE ? null : v)}
                  />
                </SimpleGrid>
                <TextInput
                  label={t("orders.quantityM3")}
                  inputMode="decimal"
                  value={quantity}
                  error={quantityError}
                  onChange={(e) => setQuantity(e.currentTarget.value)}
                />
              </FormSection>
              <FormSection title={t("orders.sectionDelivery")}>
                <DestinationPicker value={place} onChange={setPlace} />
                <Group gap="xl">
                  <Switch label={t("orders.collected")} checked={collected} onChange={(e) => setCollected(e.currentTarget.checked)} />
                  <Switch label={t("orders.pump")} checked={withPump} onChange={(e) => setWithPump(e.currentTarget.checked)} />
                </Group>
                {kmShown && (
                  <TextInput
                    label={t("orders.km")}
                    inputMode="numeric"
                    value={km}
                    error={km.trim() && kmValue === null ? t("orders.kmInvalid") : undefined}
                    onChange={(e) => setKm(e.currentTarget.value)}
                  />
                )}
              </FormSection>
              {kind === "sale" && canDiscount && (
                <FormSection title={t("orders.sectionPrice")}>
                  <TextInput
                    label={t("orders.discount")}
                    inputMode="decimal"
                    enterKeyHint="done"
                    value={discount}
                    description={ceiling?.discount_max_pct ? t("orders.discountCeiling", { max: formatPct(ceiling.discount_max_pct) }) : undefined}
                    error={discountError}
                    onChange={(e) => setDiscount(e.currentTarget.value)}
                  />
                </FormSection>
              )}
            </Stack>
          </Grid.Col>
          <Grid.Col span={{ base: 12, md: 5 }} className="order-summary">
            <Stack>
              {kind === "sale" ? (
                <QuoteCard quote={shownQuote} loading={quoteLoading} hint={kind === "sale" && body === null ? t("orders.quoteHint") : undefined} />
              ) : (
                <Card>
                  <Text size="sm" c="dimmed">
                    {t("orders.internalNoPrice")}
                  </Text>
                </Card>
              )}
              {kind === "sale" && walkInMode && (
                <Alert color="blue" title={t("orders.walkIn.payInFull")}>
                  <Text size="sm">{t("orders.walkIn.payInFullHint")}</Text>
                </Alert>
              )}
              {kind === "sale" && !walkInMode && (
                <CustomerAccountSummary customerId={customerId}>
                  {(account) =>
                    // Only against a settled Quote, never the previous one shown while recalculating.
                    shownQuote && !quoteLoading && overBalance(shownQuote.total_ttc, account.balance) ? (
                      <Alert color="orange" p="xs" mt={4} role="alert">
                        <Text size="sm">{t("orders.overBalance")}</Text>
                      </Alert>
                    ) : null
                  }
                </CustomerAccountSummary>
              )}
              <DeliverySuggestionCard
                plantId={plantId}
                quantity={quantityValue}
                collected={collected}
                withPump={withPump}
                pumpId={pumpId}
                prices={priceList.data}
                onPumpChange={setPumpId}
                onAddPump={() => setWithPump(true)}
              />
              <Button type="submit" size="md" loading={create.isPending} disabled={!body}>
                {t("orders.submit")}
              </Button>
            </Stack>
          </Grid.Col>
        </Grid>
      </Stack>
    </form>
  );
}
