import { Alert, Button, Group, SimpleGrid, Stack, Text, Title } from "@mantine/core";
import { useTranslation } from "react-i18next";
import { useParams } from "react-router-dom";

import { useAuth } from "../auth/AuthProvider";

import { ApiError, errorMessage } from "../api/errors";
import { formatDateTime, formatM3 } from "../format";
import { useDeliveryNote } from "./queries";
import { Barcode } from "./Barcode";
import { BackLink } from "../layout/BackLink";
import { ShareButton } from "../ui/ShareButton";
import "./deliveryNote.css";

function Line({ label, value }: { label: string; value: string | null | undefined }) {
  if (!value) return null;
  return (
    <Group gap="xs" wrap="nowrap" align="baseline">
      <Text size="sm" c="dimmed" w={150} style={{ flexShrink: 0 }}>
        {label}
      </Text>
      <Text size="sm" fw={500}>
        {value}
      </Text>
    </Group>
  );
}

export function DeliveryNotePage() {
  const { t } = useTranslation();
  const { id = "" } = useParams();
  const note = useDeliveryNote(id);
  const w = note.data;
  const { user } = useAuth();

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
            <Button onClick={() => window.print()}>{t("deliveryNote.print")}</Button>
            <ShareButton title={t("deliveryNote.shareTitle", { number: w.number })} url={window.location.href} />
          </Group>
          <div className="delivery-note">
            {w.status === "cancelled" && (
              <div className="delivery-note-cancelled">{t("deliveryNote.cancelled")}</div>
            )}
            <Stack gap="xs">
              <Text ta="center" fw={700} size="lg">
                {w.company_name}
              </Text>
              <Title order={3} ta="center">
                {t("deliveryNote.title")}
              </Title>
              <Group justify="center" my="xs">
                <Barcode value={w.number} />
              </Group>
              <Text ta="center" fw={700} size="md">
                {w.number}
              </Text>
              <Line label={t("deliveryNote.date")} value={formatDateTime(w.created_at)} />
              <Line label={t("deliveryNote.plant")} value={`${w.plant.code} — ${w.plant.name}`} />
              <Line label={t("deliveryNote.order")} value={w.order_number} />
              <Line
                label={w.customer ? t("deliveryNote.customer") : t("deliveryNote.recipient")}
                value={w.customer ? w.customer.display_name : (w.internal_recipient ?? "")}
              />
              {w.customer?.phone && <Line label={t("deliveryNote.phone")} value={w.customer.phone} />}
              <Line label={t("deliveryNote.destination")} value={w.destination} />
              <Line label={t("deliveryNote.product")} value={`${w.product.code} — ${w.product.name}`} />
              {w.admixture && (
                <Line
                  label={t("deliveryNote.admixture")}
                  value={`${w.admixture.name}${w.admixture.dosage ? ` ${w.admixture.dosage}` : ""}`}
                />
              )}
              <Line label={t("deliveryNote.quantity")} value={formatM3(w.quantity_m3)} />
              <Line label={t("deliveryNote.truck")} value={w.truck} />
              <Line label={t("deliveryNote.driver")} value={w.driver} />
              <Line
                label={t("deliveryNote.mode")}
                value={w.collected ? t("deliveryNote.collected") : t("deliveryNote.delivered")}
              />
              {w.with_pump && <Line label={t("deliveryNote.pump")} value="✓" />}
              <SimpleGrid cols={2} mt="md">
                <div className="delivery-note-sign">{t("deliveryNote.driverSign")}</div>
                <div className="delivery-note-sign">{t("deliveryNote.customerSign")}</div>
              </SimpleGrid>
            </Stack>
          </div>
        </>
      )}
    </Stack>
  );
}
