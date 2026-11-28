import { Alert, Button, Group, Stack } from "@mantine/core";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { useParams } from "react-router-dom";

import { ApiError, errorMessage } from "../api/errors";
import { formatDateTime, formatDzd, formatM3, formatPct } from "../format";
import { BackLink } from "../layout/BackLink";
import { InfoBox, InfoBoxes, labelled, PrintSection, PrintTable, Signatures, Totals, type TotalRow } from "../print/parts";
import { PrintDocument } from "../print/PrintDocument";
import { usePrintCopies } from "../print/usePrintCopies";
import { type Order, type OrderSheet, useOrder, useOrderSheet } from "./queries";
import { displayStatus } from "./StatusBadge";
import { useWithdrawals } from "./withdrawalQueries";

/** The printed Order: a recap at order taking, and later what was paid and delivered.
 * Every amount is the API's; nothing is computed here. */
export function OrderSheetPage() {
  const { t } = useTranslation();
  const { id = "" } = useParams();
  const { copies, print } = usePrintCopies();
  const order = useOrder(id);
  const sheet = useOrderSheet(id);
  const withdrawals = useWithdrawals(id);
  const o = order.data;
  const s = sheet.data;
  const ws = withdrawals.data;
  const error = order.error ?? sheet.error ?? withdrawals.error;

  return (
    <Stack>
      {error && (
        <Alert color="red" role="alert">
          {errorMessage(error instanceof ApiError ? error.code : "network")}
        </Alert>
      )}
      {o && s && ws && (
        <>
          <BackLink to={`/orders/${o.id}`} label={t("orderSheet.back", { number: o.number })} />
          <Group className="no-print">
            <Button onClick={print}>{t("orderSheet.print")}</Button>
          </Group>
          <PrintDocument
            companyName={s.company_name}
            title={t("orderSheet.title")}
            number={o.number}
            at={o.created_at}
            copies={copies}
          >
            <InfoBoxes>
              <WhoBox order={o} sheet={s} />
              <InfoBox
                label={t("orderSheet.delivery")}
                lines={[
                  o.collected ? t("orderSheet.collected") : t("orderSheet.delivered"),
                  labelled(t("orderSheet.destinationShort"), o.destination),
                  labelled(t("orderSheet.plantShort"), `${o.plant.code} — ${o.plant.name}`),
                  o.with_pump ? [t("orderSheet.withPump"), o.pump_label].filter(Boolean).join(" — ") : null,
                  labelled(t("orderSheet.statusShort"), t(`orderStatus.${displayStatus(o)}`)),
                ]}
              />
            </InfoBoxes>
            {o.kind === "sale" && s.concrete_ht !== null ? <SaleLines order={o} sheet={s} /> : <InternalLines order={o} />}
            {ws.length > 0 && (
              <PrintSection title={t("orderSheet.deliveries")}>
                <PrintTable
                  head={[
                    { label: t("orderSheet.noteNumber") },
                    { label: t("orderSheet.date") },
                    { label: t("orderSheet.truck") },
                    { label: t("orderSheet.qty"), align: "right" },
                    { label: t("orderSheet.state") },
                  ]}
                  rows={ws.map((w) => [
                    <span>{w.number}</span>,
                    formatDateTime(w.exited_at ?? w.created_at),
                    w.truck,
                    formatM3(w.quantity_m3),
                    `${t(`withdrawalStatus.${w.status}`)}${w.paper ? ` (${t("orderSheet.paper")})` : ""}`,
                  ])}
                />
                <Totals
                  rows={[
                    { label: t("orderSheet.exited"), value: formatM3(o.exited_m3) },
                    { label: t("orderSheet.leftToDeliver"), value: formatM3(s.left_to_deliver_m3), strong: true },
                  ]}
                />
              </PrintSection>
            )}
            <Signatures labels={[t("orderSheet.agentSign"), t("orderSheet.customerSign")]} />
          </PrintDocument>
        </>
      )}
    </Stack>
  );
}

function WhoBox({ order, sheet }: { order: Order; sheet: OrderSheet }) {
  const { t } = useTranslation();
  if (!sheet.customer) {
    return <InfoBox label={t("orderSheet.recipient")} lines={[order.internal_recipient]} />;
  }
  return (
    <InfoBox
      label={t("orderSheet.customer")}
      lines={[
        sheet.customer.display_name,
        labelled(t("orderSheet.phoneShort"), sheet.customer.phone),
        labelled(t("orderSheet.nifShort"), sheet.customer.nif),
      ]}
    />
  );
}

function productCell(order: Order, detail: ReactNode = null) {
  return (
    <>
      <div className="print-strong">{`${order.product.code} — ${order.product.name}`}</div>
      {order.admixture && (
        <div className="print-detail">
          {`${order.admixture.name}${order.admixture.dosage ? ` ${order.admixture.dosage}` : ""}`}
        </div>
      )}
      {detail}
    </>
  );
}

/** The unit prices copied on the Order, shown as stored (no arithmetic). */
function PriceDetail({ order }: { order: Order }) {
  const { t } = useTranslation();
  const p = order.prices;
  if (!p) return null;
  const parts = [
    t("orderSheet.detailProduct", { price: formatDzd(p.product_m3) }),
    order.collected ? null : t("orderSheet.detailTransport", { km: order.km, price: formatDzd(p.transport_km) }),
    p.admixture_m3 ? t("orderSheet.detailAdmixture", { price: formatDzd(p.admixture_m3) }) : null,
    order.with_pump ? t("orderSheet.detailPump", { price: formatDzd(p.pump_m3) }) : null,
  ].filter(Boolean);
  return <div className="print-detail">{parts.join(" · ")}</div>;
}

function SaleLines({ order, sheet }: { order: Order; sheet: OrderSheet }) {
  const { t } = useTranslation();
  const rows: ReactNode[][] = [
    [
      productCell(order, <PriceDetail order={order} />),
      formatM3(order.quantity_m3),
      formatDzd(order.unit_price_ht ?? "0"),
      formatDzd(sheet.concrete_ht ?? "0"),
    ],
  ];
  if (order.with_pump) {
    rows.push([t("orderSheet.pumpTravel", { km: order.km }), "", "", formatDzd(order.pump_travel_ht ?? "0")]);
  }
  if (Number(order.discount_pct) > 0) {
    rows.push([t("orderSheet.discount", { pct: formatPct(order.discount_pct) }), "", "", `-${formatDzd(sheet.discount_ht ?? "0")}`]);
  }
  const totals: TotalRow[] = [
    { label: t("orderSheet.totalHt"), value: formatDzd(order.total_ht ?? "0") },
    { label: t("orderSheet.vat", { rate: Number(order.vat_rate ?? "19") }), value: formatDzd(order.vat ?? "0") },
    { label: t("orderSheet.totalTtc"), value: formatDzd(order.total_ttc ?? "0"), bar: true },
  ];
  if (sheet.paid !== null && sheet.left_to_pay !== null) {
    totals.push(
      { label: t("orderSheet.paid"), value: formatDzd(sheet.paid) },
      ...(sheet.returned && sheet.returned !== "0.00"
        ? [{ label: t("orderSheet.returned"), value: formatDzd(sheet.returned) }]
        : []),
      { label: t("orderSheet.leftToPay"), value: formatDzd(sheet.left_to_pay), strong: true },
    );
  }
  return (
    <>
      <PrintTable
        head={[
          { label: t("orderSheet.designation") },
          { label: t("orderSheet.qty"), align: "right" },
          { label: t("orderSheet.unitHt"), align: "right" },
          { label: t("orderSheet.amountHt"), align: "right" },
        ]}
        rows={rows}
      />
      <Totals rows={totals} />
    </>
  );
}

function InternalLines({ order }: { order: Order }) {
  const { t } = useTranslation();
  return (
    <PrintTable
      head={[{ label: t("orderSheet.designation") }, { label: t("orderSheet.qty"), align: "right" }]}
      rows={[[productCell(order), formatM3(order.quantity_m3)]]}
    />
  );
}
