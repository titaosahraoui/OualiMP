import { Alert, Button, Group, Stack } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { useParams } from "react-router-dom";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { formatDzd } from "../format";
import { BackLink } from "../layout/BackLink";
import { InfoBox, InfoBoxes, labelled, PrintSection, Signatures, Totals, type TotalRow } from "../print/parts";
import { PrintDocument } from "../print/PrintDocument";
import { usePrintCopies } from "../print/usePrintCopies";
import { ShareButton } from "../ui/ShareButton";

type OrderLines = { order_number: string; is_increase: boolean; charge_ttc: string; left_after: string };
type RefundLines = { order_number: string; reason: string };

/** The Receipt of an Account Top-up (Deposit), an Order Payment, or a cash Refund: one numbering series. */
export function ReceiptPage({ kind = "deposit" }: { kind?: "deposit" | "order" | "refund" }) {
  const { t } = useTranslation();
  const { id = "" } = useParams();
  const { copies, print } = usePrintCopies();
  const receipt = useQuery({
    queryKey: ["receipt", kind, id],
    retry: false,
    queryFn: async () => {
      if (kind === "order") {
        const { data, error } = await api.GET("/api/order-payments/{payment_id}/receipt", {
          params: { path: { payment_id: id } },
        });
        if (!data) throw new ApiError(errorCode(error));
        return data;
      }
      if (kind === "refund") {
        const { data, error } = await api.GET("/api/refunds/{refund_id}/receipt", {
          params: { path: { refund_id: id } },
        });
        if (!data) throw new ApiError(errorCode(error));
        return data;
      }
      const { data, error } = await api.GET("/api/deposits/{deposit_id}/receipt", {
        params: { path: { deposit_id: id } },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
  const r = receipt.data;
  const order = r && "charge_ttc" in r ? (r as unknown as OrderLines) : null;
  const refund = kind === "refund" && r ? (r as unknown as RefundLines) : null;
  const cancelledAt = r && "cancelled_at" in r ? (r.cancelled_at as string | null) : null;
  const method = r && "method" in r ? (r.method as string) : kind === "refund" ? "cash" : null;
  const reference = r && "reference" in r ? (r.reference as string | null) : null;
  const bank = r && "bank" in r ? (r.bank as string | null) : null;

  const title = refund ? t("receipt.refundTitle") : order ? t("receipt.orderTitle") : t("receipt.title");

  const designation = order ? (
    <>
      <span>{order.is_increase ? t("receipt.increaseLine") : t("receipt.orderLine")} </span>
      <span className="print-strong">{order.order_number}</span>
    </>
  ) : refund ? (
    <>
      <span>{t("receipt.refundLine")} </span>
      <span className="print-strong">{refund.order_number}</span>
      <div className="print-detail">
        <span>{t("receipt.reason")} : </span>
        <span>{refund.reason}</span>
      </div>
    </>
  ) : (
    t("receipt.depositLine")
  );

  const totals: TotalRow[] = r
    ? order
      ? [
          {
            label: order.is_increase ? t("receipt.increaseTotalTtc") : t("receipt.orderTotalTtc"),
            value: formatDzd(order.charge_ttc),
          },
          { label: t("receipt.paidBar"), value: formatDzd(r.amount), bar: true },
          { label: t("receipt.leftAfter"), value: formatDzd(order.left_after), strong: true },
        ]
      : [{ label: refund ? t("receipt.refundBar") : t("receipt.depositBar"), value: formatDzd(r.amount), bar: true }]
    : [];

  return (
    <Stack>
      {receipt.isError && (
        <Alert color="red" role="alert">
          {errorMessage(receipt.error instanceof ApiError ? receipt.error.code : "network")}
        </Alert>
      )}
      {r && (
        <>
          <BackLink to="/cash" label={t("cashDesk.back")} />
          <Group className="no-print">
            <Button onClick={print}>{t("receipt.print")}</Button>
            <ShareButton title={t("receipt.shareTitle", { number: r.number })} url={window.location.href} />
          </Group>
          <PrintDocument
            companyName={r.company_name}
            title={title}
            number={r.number}
            at={r.at}
            cancelled={!!cancelledAt}
            cancelledLabel={t("receipt.cancelled")}
            copies={copies}
          >
            <InfoBoxes>
              <InfoBox
                label={t("receipt.customer")}
                lines={[
                  r.customer.display_name,
                  labelled(t("receipt.phoneShort"), r.customer.phone),
                  labelled(t("receipt.nifShort"), r.customer.nif),
                ]}
              />
              <InfoBox
                label={t("receipt.payment")}
                lines={[
                  method ? t(`methods.${method}`) : null,
                  labelled(t("receipt.referenceShort"), reference),
                  labelled(t("receipt.bank"), bank),
                  labelled(t("receipt.cashierShort"), r.cashier_name),
                ]}
              />
            </InfoBoxes>
            <PrintSection title={t("receipt.designation")}>
              <div className="print-object">{designation}</div>
            </PrintSection>
            <Totals rows={totals} />
            <Signatures labels={[t("receipt.cashierSign"), t("receipt.customerSign")]} />
          </PrintDocument>
        </>
      )}
    </Stack>
  );
}
