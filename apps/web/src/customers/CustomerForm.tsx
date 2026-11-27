import { Alert, Button, Group, Modal, Radio, Stack, Switch, TextInput } from "@mantine/core";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { useAuth } from "../auth/AuthProvider";
import { CUSTOMERS_KEY, errorText, type Customer } from "./queries";

type Kind = Customer["kind"];

const orNull = (s: string) => s.trim() || null;

/** Create (no `customer`) or edit a Customer. Server errors are shown in French via `errors.<code>`. */
export function CustomerForm({
  customer,
  onClose,
  onSaved,
}: {
  customer?: Customer;
  onClose: () => void;
  onSaved?: (customer: Customer) => void;
}) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [kind, setKind] = useState<Kind>(customer?.kind ?? "business");
  const [companyName, setCompanyName] = useState(customer?.company_name ?? "");
  const [name, setName] = useState(customer?.name ?? "");
  const [phone, setPhone] = useState(customer?.phone ?? "");
  const [nif, setNif] = useState(customer?.nif ?? "");
  const [rc, setRc] = useState(customer?.rc ?? "");
  const [active, setActive] = useState(customer?.active ?? true);
  const canToggleActive = !!customer && (user?.role === "manager" || user?.role === "admin");

  const save = useMutation({
    mutationFn: async () => {
      const fields = {
        kind,
        company_name: kind === "business" ? orNull(companyName) : null,
        name: kind === "individual" ? orNull(name) : null,
        phone: orNull(phone),
        nif: orNull(nif),
        rc: orNull(rc),
      };
      if (customer) {
        const { data, error } = await api.PATCH("/api/customers/{customer_id}", {
          params: { path: { customer_id: customer.id } },
          body: canToggleActive ? { ...fields, active } : fields,
        });
        if (!data) throw new ApiError(errorCode(error));
        return data;
      }
      const { data, error } = await api.POST("/api/customers", { body: fields });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: async (saved) => {
      await queryClient.invalidateQueries({ queryKey: CUSTOMERS_KEY });
      onSaved?.(saved);
      onClose();
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }

  return (
    <Modal
      opened
      onClose={onClose}
      closeButtonProps={{ "aria-label": t("common.close") }}
      title={customer ? t("customers.editTitle", { name: customer.display_name }) : t("customers.newTitle")}
    >
      <form onSubmit={onSubmit}>
        <Stack>
          {save.isError && (
            <Alert color="red" role="alert">
              {errorText(save.error, errorMessage)}
            </Alert>
          )}
          <Radio.Group label={t("customers.kind")} value={kind} onChange={(v) => setKind(v as Kind)}>
            <Group mt={4}>
              <Radio value="business" label={t("customers.business")} />
              <Radio value="individual" label={t("customers.individual")} />
            </Group>
          </Radio.Group>
          {kind === "business" ? (
            <TextInput
              label={t("customers.companyName")}
              description={t("customers.hintCompany")}
              value={companyName}
              onChange={(e) => setCompanyName(e.currentTarget.value)}
              data-autofocus
            />
          ) : (
            <TextInput
              label={t("customers.name")}
              description={t("customers.hintName")}
              value={name}
              onChange={(e) => setName(e.currentTarget.value)}
              data-autofocus
            />
          )}
          <TextInput
            label={t("customers.phone")}
            inputMode="tel"
            autoComplete="tel"
            value={phone}
            onChange={(e) => setPhone(e.currentTarget.value)}
          />
          <TextInput label={t("customers.nif")} inputMode="numeric" value={nif} onChange={(e) => setNif(e.currentTarget.value)} />
          <TextInput label={t("customers.rc")} value={rc} onChange={(e) => setRc(e.currentTarget.value)} />
          {canToggleActive && (
            <Switch label={t("customers.active")} checked={active} onChange={(e) => setActive(e.currentTarget.checked)} />
          )}
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" loading={save.isPending}>
              {t("common.save")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}
