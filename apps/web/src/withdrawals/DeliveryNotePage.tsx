import { Alert, Button, Group, Stack } from "@mantine/core";
import { useTranslation } from "react-i18next";
import { useParams } from "react-router-dom";

import { useAuth } from "../auth/AuthProvider";

import { ApiError, errorMessage } from "../api/errors";
import { formatM3 } from "../format";
import { BackLink } from "../layout/BackLink";
import { InfoBox, InfoBoxes, labelled, PrintTable, Signatures } from "../print/parts";
import { PrintDocument } from "../print/PrintDocument";
import { usePrintCopies } from "../print/usePrintCopies";
import { ShareButton } from "../ui/ShareButton";
import { Barcode } from "./Barcode";
import { useDeliveryNote } from "./queries";

export function DeliveryNotePage() {
  const { t } = useTranslation();
  const { id = "" } = useParams();
  const note = useDeliveryNote(id);
  const w = note.data;
  const { user } = useAuth();
  const { copies, print } = usePrintCopies();

  return (
    <Stack>
      {note.isError && (
        <Alert color="red" role="alert">
          {errorMessage(note.error instanceof ApiError ? note.error.code : "network")}
        </Alert>
      )}
      {w && (
        <>
          {/* A Gate Guard cannot open Orders: their way back is the gate. */}
          {user?.role === "gate_guard" ? (
            <BackLink to="/gate" label={t("nav.gate")} />
          ) : (
            <BackLink to={`/orders/${w.order_id}`} label={t("deliveryNote.backToOrder", { number: w.order_number })} />
          )}
          <Group className="no-print">
            <Button onClick={print}>{t("deliveryNote.print")}</Button>
            <ShareButton title={t("deliveryNote.shareTitle", { number: w.number })} url={window.location.href} />
          </Group>
          <PrintDocument
            companyName={w.company_name}
            title={t("deliveryNote.title")}
            number={w.number}
            at={w.created_at}
            cancelled={w.status === "cancelled"}
            cancelledLabel={t("deliveryNote.cancelled")}
            copies={copies}
          >
            <div className="print-barcode">
              <Barcode value={w.number} />
            </div>
            <InfoBoxes>
              <InfoBox
                label={w.customer ? t("deliveryNote.customer") : t("deliveryNote.recipient")}
                lines={[
                  w.customer ? w.customer.display_name : w.internal_recipient,
                  labelled(t("deliveryNote.phoneShort"), w.customer?.phone),
                  labelled(t("deliveryNote.orderShort"), w.order_number),
                ]}
              />
              <InfoBox
                label={t("deliveryNote.delivery")}
                lines={[
                  w.collected ? t("deliveryNote.collected") : t("deliveryNote.delivered"),
                  labelled(t("deliveryNote.destinationShort"), w.destination),
                  labelled(t("deliveryNote.plantShort"), `${w.plant.code} — ${w.plant.name}`),
                  w.with_pump ? t("deliveryNote.withPump") : null,
                  labelled(t("deliveryNote.truckShort"), w.truck),
                  labelled(t("deliveryNote.driverShort"), w.driver),
                ]}
              />
            </InfoBoxes>
            <PrintTable
              head={[{ label: t("deliveryNote.product") }, { label: t("deliveryNote.quantity"), align: "right" }]}
              rows={[
                [
                  <>
                    <div className="print-strong">{`${w.product.code} — ${w.product.name}`}</div>
                    {w.admixture && (
                      <div className="print-detail">
                        <span>{t("deliveryNote.admixture")} : </span>
                        <span>{`${w.admixture.name}${w.admixture.dosage ? ` ${w.admixture.dosage}` : ""}`}</span>
                      </div>
                    )}
                  </>,
                  <span className="print-strong">{formatM3(w.quantity_m3)}</span>,
                ],
              ]}
            />
            <Signatures labels={[t("deliveryNote.driverSign"), t("deliveryNote.customerSign")]} />
          </PrintDocument>
        </>
      )}
    </Stack>
  );
}
