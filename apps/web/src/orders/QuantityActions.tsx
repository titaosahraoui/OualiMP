import { Alert, Button, Group, Modal, Stack, Text, Textarea, TextInput } from "@mantine/core";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { ApiError, errorMessage } from "../api/errors";
import { useAuth } from "../auth/AuthProvider";
import { formatDzd, formatM3, looksLikeGroupedThousands } from "../format";
import { parseQuantity } from "./parse";
import { useApproveIncrease, useCancelIncrease, useRequestIncrease } from "./increaseQueries";
import { useCloseEarlyOrder, useReduceOrder, type Order } from "./queries";

function IncreaseModal({ order, onClose }: { order: Order; onClose: () => void }) {
  const { t } = useTranslation();
  const request = useRequestIncrease(order.id);
  const [qty, setQty] = useState("");

  const parsed = parseQuantity(qty);
  const error =
    qty.trim() && parsed === null
      ? looksLikeGroupedThousands(qty)
        ? t("orders.quantityAmbiguous")
        : t("orders.quantityInvalid")
      : undefined;

  const canSubmit = !!parsed && !error;

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!canSubmit) return;
    request.mutate({ quantity_m3: parsed }, { onSuccess: onClose });
  }

  return (
    <Modal
      opened
      onClose={onClose}
      title={t("orders.increaseQuantityTitle", { number: order.number })}
      closeButtonProps={{ "aria-label": t("common.close") }}
    >
      <form onSubmit={handleSubmit}>
        <Stack>
          {request.error && (
            <Alert color="red" role="alert">
              {errorMessage(request.error instanceof ApiError ? request.error.code : "network")}
            </Alert>
          )}
          <TextInput
            label={t("orders.quantityToAddM3")}
            inputMode="decimal"
            value={qty}
            error={error}
            onChange={(e) => setQty(e.currentTarget.value)}
            data-autofocus
          />
          <Group justify="flex-end" mt="md">
            <Button variant="default" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" loading={request.isPending} disabled={!canSubmit}>
              {t("orders.increaseConfirm")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

function ReduceModal({ order, onClose }: { order: Order; onClose: () => void }) {
  const { t } = useTranslation();
  const reduce = useReduceOrder(order.id);
  const [qty, setQty] = useState("");
  const [reason, setReason] = useState("");

  const parsed = parseQuantity(qty);
  const withdrawn = Number(order.withdrawn_m3);
  const current = Number(order.quantity_m3);
  const numParsed = parsed ? Number(parsed) : null;

  const isRangeValid = numParsed !== null && numParsed >= withdrawn && numParsed < current;
  const qtyError =
    qty.trim() && (parsed === null || !isRangeValid)
      ? looksLikeGroupedThousands(qty)
        ? t("orders.quantityAmbiguous")
        : t("orders.quantityInvalid")
      : undefined;

  const isReasonValid = reason.trim().length >= 3;
  const canSubmit = isRangeValid && !qtyError && isReasonValid;

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!canSubmit) return;
    reduce.mutate({ new_quantity_m3: parsed!, reason: reason.trim() }, { onSuccess: onClose });
  }

  return (
    <Modal
      opened
      onClose={onClose}
      title={t("orders.reduceQuantityTitle", { number: order.number })}
      closeButtonProps={{ "aria-label": t("common.close") }}
    >
      <form onSubmit={handleSubmit}>
        <Stack>
          {reduce.error && (
            <Alert color="red" role="alert">
              {errorMessage(reduce.error instanceof ApiError ? reduce.error.code : "network")}
            </Alert>
          )}
          <Text size="sm">
            {t("orders.reduceExplanation", { withdrawn: formatM3(order.withdrawn_m3), quantity: formatM3(order.quantity_m3) })}
          </Text>
          {order.kind === "sale" && (
            <Text size="sm" c="dimmed">
              {t("orders.reduceCreditWarning")}
            </Text>
          )}
          <TextInput
            label={t("orders.newQuantityM3")}
            inputMode="decimal"
            value={qty}
            error={qtyError}
            onChange={(e) => setQty(e.currentTarget.value)}
            data-autofocus
          />
          <Textarea
            label={t("orders.reason")}
            value={reason}
            onChange={(e) => setReason(e.currentTarget.value)}
            required
            minRows={2}
          />
          <Group justify="flex-end" mt="md">
            <Button variant="default" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" loading={reduce.isPending} disabled={!canSubmit}>
              {t("orders.reduceConfirm")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

function CloseEarlyModal({ order, onClose }: { order: Order; onClose: () => void }) {
  const { t } = useTranslation();
  const close = useCloseEarlyOrder(order.id);
  const [reason, setReason] = useState("");

  const isReasonValid = reason.trim().length >= 3;

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!isReasonValid) return;
    close.mutate(reason.trim(), { onSuccess: onClose });
  }

  return (
    <Modal
      opened
      onClose={onClose}
      title={t("orders.closeOrderTitle", { number: order.number })}
      closeButtonProps={{ "aria-label": t("common.close") }}
    >
      <form onSubmit={handleSubmit}>
        <Stack>
          {close.error && (
            <Alert color="red" role="alert">
              {errorMessage(close.error instanceof ApiError ? close.error.code : "network")}
            </Alert>
          )}
          <Text size="sm">
            {t("orders.closeExplanation", { withdrawn: formatM3(order.withdrawn_m3), remaining: formatM3(order.remaining_m3) })}
          </Text>
          {order.kind === "sale" && (
            <Text size="sm" c="dimmed">
              {t("orders.closeCreditWarning")}
            </Text>
          )}
          <Textarea
            label={t("orders.reason")}
            value={reason}
            onChange={(e) => setReason(e.currentTarget.value)}
            required
            minRows={2}
            data-autofocus
          />
          <Group justify="flex-end" mt="md">
            <Button variant="default" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button color="orange" type="submit" loading={close.isPending} disabled={!isReasonValid}>
              {t("orders.closeConfirm")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

export function QuantityActions({ order }: { order: Order }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const [dialog, setDialog] = useState<"increase" | "reduce" | "close" | null>(null);

  const cancelIncrease = useCancelIncrease(order.id);
  const approveIncrease = useApproveIncrease(order.id);

  const role = user?.role;
  const isManager = role === "manager" || role === "admin";
  const canCreate = role === "commercial_agent" || isManager;

  const isOpenOrInProgress = order.status === "open" || order.status === "in_progress";
  const canModifyQuantity = isOpenOrInProgress || order.status === "completed";
  const hasPending = !!order.pending_increase;

  return (
    <>
      {hasPending && (
        <Alert color="blue">
          <Group justify="space-between" align="center">
            <Text size="sm" fw={500}>
              {t("orders.pendingIncreaseBanner", {
                quantity: formatM3(order.pending_increase!.quantity_m3),
                amount: order.pending_increase!.amount_ttc
                  ? ` — ${formatDzd(order.pending_increase!.amount_ttc)}`
                  : "",
              })}
            </Text>
            <Group gap="xs">
              {canCreate && (
                <Button
                  size="xs"
                  variant="subtle"
                  color="red"
                  loading={cancelIncrease.isPending}
                  onClick={() => cancelIncrease.mutate(order.pending_increase!.id)}
                >
                  {t("orders.cancelIncrease")}
                </Button>
              )}
              {isManager && order.kind === "internal" && (
                <Button
                  size="xs"
                  variant="light"
                  loading={approveIncrease.isPending}
                  onClick={() => approveIncrease.mutate(order.pending_increase!.id)}
                >
                  {t("orders.approveIncrease")}
                </Button>
              )}
            </Group>
          </Group>
        </Alert>
      )}

      {canModifyQuantity && !hasPending && (
        <Group>
          {canCreate && (
            <Button variant="light" onClick={() => setDialog("increase")}>
              {t("orders.increaseQuantity")}
            </Button>
          )}
          {isManager && isOpenOrInProgress && (
            <Button variant="light" onClick={() => setDialog("reduce")}>
              {t("orders.reduceQuantity")}
            </Button>
          )}
          {isManager && isOpenOrInProgress && (
            <Button variant="light" color="orange" onClick={() => setDialog("close")}>
              {t("orders.closeOrder")}
            </Button>
          )}
        </Group>
      )}

      {dialog === "increase" && <IncreaseModal order={order} onClose={() => setDialog(null)} />}
      {dialog === "reduce" && <ReduceModal order={order} onClose={() => setDialog(null)} />}
      {dialog === "close" && <CloseEarlyModal order={order} onClose={() => setDialog(null)} />}
    </>
  );
}
