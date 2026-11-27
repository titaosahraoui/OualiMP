import { Alert, Button, Group, Modal, Stack, Switch, Table, Tabs, Text, TextInput, Title } from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { TableScroll } from "../ui/TableScroll";

type Product = components["schemas"]["ProductOut"];
type Admixture = components["schemas"]["AdmixtureOut"];
const PRODUCTS_KEY = ["admin", "products"];
const ADMIXTURES_KEY = ["admin", "admixtures"];

function messageOf(error: unknown): string {
  return errorMessage(error instanceof ApiError ? error.code : "network");
}

function useProducts() {
  return useQuery({
    queryKey: PRODUCTS_KEY,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/products", { params: { query: { include_inactive: true } } });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

function useAdmixtures() {
  return useQuery({
    queryKey: ADMIXTURES_KEY,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/admixtures", { params: { query: { include_inactive: true } } });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

/** Both lists are also read by the Price List form, so invalidate the shared prefix. */
function useInvalidateCatalogue() {
  const queryClient = useQueryClient();
  return () => Promise.all([queryClient.invalidateQueries({ queryKey: ["admin"] }), queryClient.invalidateQueries({ queryKey: ["catalogue"] })]);
}

function useToggleProduct() {
  const invalidate = useInvalidateCatalogue();
  return useMutation({
    mutationFn: async (p: Product) => {
      const { data, error } = await api.PATCH("/api/products/{product_id}", {
        params: { path: { product_id: p.id } },
        body: { active: !p.active },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: invalidate,
  });
}

function useToggleAdmixture() {
  const invalidate = useInvalidateCatalogue();
  return useMutation({
    mutationFn: async (a: Admixture) => {
      const { data, error } = await api.PATCH("/api/admixtures/{admixture_id}", {
        params: { path: { admixture_id: a.id } },
        body: { active: !a.active },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: invalidate,
  });
}

function ProductForm({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const invalidate = useInvalidateCatalogue();
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const save = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/products", { body: { code: code.trim(), name: name.trim() } });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: async () => {
      await invalidate();
      onClose();
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }

  return (
    <Modal opened onClose={onClose} closeButtonProps={{ "aria-label": t("common.close") }} title={t("catalogue.newProduct")}>
      <form onSubmit={onSubmit}>
        <Stack>
          {save.isError && (
            <Alert color="red" role="alert">
              {messageOf(save.error)}
            </Alert>
          )}
          <TextInput label={t("catalogue.code")} value={code} maxLength={10} onChange={(e) => setCode(e.currentTarget.value)} data-autofocus />
          <TextInput label={t("catalogue.designation")} value={name} maxLength={120} onChange={(e) => setName(e.currentTarget.value)} />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" loading={save.isPending} disabled={!code.trim() || !name.trim()}>
              {t("common.save")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

function AdmixtureForm({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const invalidate = useInvalidateCatalogue();
  const [name, setName] = useState("");
  const [dosage, setDosage] = useState("");
  const save = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/admixtures", {
        body: { name: name.trim(), dosage: dosage.trim() || null },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: async () => {
      await invalidate();
      onClose();
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }

  return (
    <Modal opened onClose={onClose} closeButtonProps={{ "aria-label": t("common.close") }} title={t("catalogue.newAdmixture")}>
      <form onSubmit={onSubmit}>
        <Stack>
          {save.isError && (
            <Alert color="red" role="alert">
              {messageOf(save.error)}
            </Alert>
          )}
          <TextInput label={t("catalogue.name")} value={name} maxLength={120} onChange={(e) => setName(e.currentTarget.value)} data-autofocus />
          <TextInput label={t("catalogue.dosage")} description={t("catalogue.dosageHelp")} value={dosage} maxLength={120} onChange={(e) => setDosage(e.currentTarget.value)} />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" loading={save.isPending} disabled={!name.trim()}>
              {t("common.save")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

function ProductsTab() {
  const { t } = useTranslation();
  const products = useProducts();
  const toggle = useToggleProduct();
  const [creating, setCreating] = useState(false);

  return (
    <Stack mt="md">
      <Group justify="flex-end">
        <Button onClick={() => setCreating(true)}>{t("catalogue.newProduct")}</Button>
      </Group>
      {products.isError && (
        <Alert color="red" role="alert">
          {messageOf(products.error)}
        </Alert>
      )}
      {toggle.isError && (
        <Alert color="red" role="alert" withCloseButton closeButtonLabel={t("common.close")} onClose={toggle.reset}>
          {messageOf(toggle.error)}
        </Alert>
      )}
      {products.data?.length === 0 && <Text c="dimmed">{t("catalogue.emptyProducts")}</Text>}
      {products.data && products.data.length > 0 && (
        <TableScroll minWidth={420}>
          <Table striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("catalogue.code")}</Table.Th>
                <Table.Th>{t("catalogue.designation")}</Table.Th>
                <Table.Th>{t("catalogue.active")}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {products.data.map((p) => (
                <Table.Tr key={p.id}>
                  <Table.Td>
                    <Text ff="monospace">{p.code}</Text>
                  </Table.Td>
                  <Table.Td>{p.name}</Table.Td>
                  <Table.Td>
                    <Switch
                      checked={p.active}
                      disabled={toggle.isPending}
                      aria-label={t("catalogue.activeFor", { label: p.code })}
                      onChange={() => toggle.mutate(p)}
                    />
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </TableScroll>
      )}
      {creating && <ProductForm onClose={() => setCreating(false)} />}
    </Stack>
  );
}

function AdmixturesTab() {
  const { t } = useTranslation();
  const admixtures = useAdmixtures();
  const toggle = useToggleAdmixture();
  const [creating, setCreating] = useState(false);

  return (
    <Stack mt="md">
      <Group justify="flex-end">
        <Button onClick={() => setCreating(true)}>{t("catalogue.newAdmixture")}</Button>
      </Group>
      {admixtures.isError && (
        <Alert color="red" role="alert">
          {messageOf(admixtures.error)}
        </Alert>
      )}
      {toggle.isError && (
        <Alert color="red" role="alert" withCloseButton closeButtonLabel={t("common.close")} onClose={toggle.reset}>
          {messageOf(toggle.error)}
        </Alert>
      )}
      {admixtures.data?.length === 0 && <Text c="dimmed">{t("catalogue.emptyAdmixtures")}</Text>}
      {admixtures.data && admixtures.data.length > 0 && (
        <TableScroll minWidth={420}>
          <Table striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("catalogue.name")}</Table.Th>
                <Table.Th>{t("catalogue.dosage")}</Table.Th>
                <Table.Th>{t("catalogue.active")}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {admixtures.data.map((a) => (
                <Table.Tr key={a.id}>
                  <Table.Td>{a.name}</Table.Td>
                  <Table.Td>{a.dosage ?? "—"}</Table.Td>
                  <Table.Td>
                    <Switch
                      checked={a.active}
                      disabled={toggle.isPending}
                      aria-label={t("catalogue.activeFor", { label: a.name })}
                      onChange={() => toggle.mutate(a)}
                    />
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </TableScroll>
      )}
      {creating && <AdmixtureForm onClose={() => setCreating(false)} />}
    </Stack>
  );
}

export function CataloguePage() {
  const { t } = useTranslation();
  return (
    <Stack>
      <Title order={2}>{t("nav.catalogue")}</Title>
      <Tabs defaultValue="products">
        <Tabs.List>
          <Tabs.Tab value="products">{t("catalogue.products")}</Tabs.Tab>
          <Tabs.Tab value="admixtures">{t("catalogue.admixtures")}</Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="products">
          <ProductsTab />
        </Tabs.Panel>
        <Tabs.Panel value="admixtures">
          <AdmixturesTab />
        </Tabs.Panel>
      </Tabs>
    </Stack>
  );
}
