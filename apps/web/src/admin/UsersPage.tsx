import {
  Alert,
  Badge,
  Button,
  Checkbox,
  Group,
  Modal,
  NativeSelect,
  PasswordInput,
  Stack,
  Switch,
  Table,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { ConfirmDeleteModal } from "../ui/ConfirmDeleteModal";
import { ShowInactiveSwitch, visible } from "../ui/ShowInactive";
import { TableScroll } from "../ui/TableScroll";

type User = components["schemas"]["UserOut"];
type Role = User["role"];

const ROLES: Role[] = ["commercial_agent", "cashier", "gate_guard", "manager", "admin"];
const USERS_KEY = ["admin", "users"];
const PLANTS_KEY = ["admin", "plants"];

export function useUsers() {
  return useQuery({
    queryKey: USERS_KEY,
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/admin/users");
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

function usePlants() {
  return useQuery({
    queryKey: PLANTS_KEY,
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/admin/plants");
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

/** Only an account that never acted on record can be deleted (`deletable`); others are deactivated. */
function useDeleteUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error, response } = await api.DELETE("/api/admin/users/{user_id}", { params: { path: { user_id: id } } });
      if (!response.ok) throw new ApiError(errorCode(error));
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: USERS_KEY }),
  });
}

function messageOf(error: unknown): string {
  return errorMessage(error instanceof ApiError ? error.code : "network");
}

/** Create (no `user`) or edit (`user`) dialog. Passwords are only set on creation or via reset. */
function UserForm({ user, onClose }: { user?: User; onClose: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const plants = usePlants();
  const [username, setUsername] = useState(user?.username ?? "");
  const [fullName, setFullName] = useState(user?.full_name ?? "");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<Role>(user?.role ?? "commercial_agent");
  const [plantIds, setPlantIds] = useState<string[]>(user?.plants.map((p) => p.id) ?? []);
  const [active, setActive] = useState(user?.active ?? true);

  const save = useMutation({
    mutationFn: async () => {
      const ids = role === "admin" ? [] : orderedIds();
      const { data, error } = user
        ? await api.PATCH("/api/admin/users/{user_id}", {
            params: { path: { user_id: user.id } },
            body: { full_name: fullName, role, plant_ids: ids, active },
          })
        : await api.POST("/api/admin/users", {
            body: { username, full_name: fullName, password, role, plant_ids: ids },
          });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: USERS_KEY });
      onClose();
    },
  });

  // Choices: active Plants, plus any Plant this user already has (even if since deactivated).
  const assigned = new Set(user?.plants.map((p) => p.id));
  const choices = (plants.data ?? []).filter((p) => p.active || assigned.has(p.id));
  const orderedIds = () => choices.filter((p) => plantIds.includes(p.id)).map((p) => p.id);

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }

  const canSubmit = fullName.trim() && (user || (username.trim() && password));

  return (
    <Modal
      opened
      onClose={onClose}
      closeButtonProps={{ "aria-label": t("common.close") }}
      title={user ? t("users.editTitle", { username: user.username }) : t("users.newTitle")}
    >
      <form onSubmit={onSubmit}>
        <Stack>
          {save.isError && (
            <Alert color="red" role="alert">
              {messageOf(save.error)}
            </Alert>
          )}
          <TextInput
            label={t("users.username")}
            description={user ? undefined : t("users.usernameHelp")}
            value={username}
            disabled={Boolean(user)}
            autoComplete="off"
            onChange={(e) => setUsername(e.currentTarget.value)}
            data-autofocus={user ? undefined : true}
          />
          <TextInput
            label={t("users.fullName")}
            value={fullName}
            maxLength={120}
            onChange={(e) => setFullName(e.currentTarget.value)}
          />
          {!user && (
            <PasswordInput
              label={t("users.password")}
              description={t("users.passwordHelp")}
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.currentTarget.value)}
            />
          )}
          <NativeSelect
            label={t("users.role")}
            value={role}
            onChange={(e) => setRole(e.currentTarget.value as Role)}
            data={ROLES.map((r) => ({ value: r, label: t(`roles.${r}`) }))}
          />
          {role === "admin" ? (
            <Text size="sm" c="dimmed">
              {t("users.adminAllPlants")}
            </Text>
          ) : (
            <Checkbox.Group label={t("users.plants")} value={plantIds} onChange={setPlantIds}>
              <Stack gap={6} mt={6}>
                {choices.map((p) => (
                  <Checkbox
                    key={p.id}
                    value={p.id}
                    label={`${p.code} — ${p.name}${p.active ? "" : ` (${t("plants.inactive").toLowerCase()})`}`}
                  />
                ))}
              </Stack>
            </Checkbox.Group>
          )}
          {user && (
            <Switch label={t("users.activeAccount")} checked={active} onChange={(e) => setActive(e.currentTarget.checked)} />
          )}
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" loading={save.isPending} disabled={!canSubmit}>
              {t("common.save")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

function ResetPasswordForm({ user, onClose, onDone }: { user: User; onClose: () => void; onDone: () => void }) {
  const { t } = useTranslation();
  const [password, setPassword] = useState("");
  const reset = useMutation({
    mutationFn: async () => {
      const { error, response } = await api.POST("/api/admin/users/{user_id}/reset-password", {
        params: { path: { user_id: user.id } },
        body: { password },
      });
      if (!response.ok) throw new ApiError(errorCode(error));
    },
    onSuccess: onDone,
  });

  return (
    <Modal
      opened
      onClose={onClose}
      closeButtonProps={{ "aria-label": t("common.close") }}
      title={t("users.resetTitle", { username: user.username })}
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          reset.mutate();
        }}
      >
        <Stack>
          <Text size="sm">{t("users.resetWarning", { username: user.username })}</Text>
          {reset.isError && (
            <Alert color="red" role="alert">
              {messageOf(reset.error)}
            </Alert>
          )}
          <PasswordInput
            label={t("users.newPassword")}
            description={t("users.passwordHelp")}
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.currentTarget.value)}
            data-autofocus
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" loading={reset.isPending} disabled={!password}>
              {t("common.save")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

export function UsersPage() {
  const { t } = useTranslation();
  const users = useUsers();
  const [editing, setEditing] = useState<User | "new" | null>(null);
  const [resetting, setResetting] = useState<User | null>(null);
  const [deleting, setDeleting] = useState<User | null>(null);
  const [showInactive, setShowInactive] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const remove = useDeleteUser();
  const shown = visible(users.data, showInactive);

  function open(action: () => void) {
    setNotice(null);
    action();
  }

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>{t("nav.users")}</Title>
        <Button onClick={() => open(() => setEditing("new"))}>{t("users.new")}</Button>
      </Group>
      <ShowInactiveSwitch label={t("users.showInactive")} checked={showInactive} onChange={setShowInactive} />

      {notice && (
        <Alert color="green" withCloseButton closeButtonLabel={t("common.close")} onClose={() => setNotice(null)}>
          {notice}
        </Alert>
      )}
      {users.isError && (
        <Alert color="red" role="alert">
          {messageOf(users.error)}
        </Alert>
      )}

      {users.data && (
        <TableScroll minWidth={640}>
          <Table striped highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("users.username")}</Table.Th>
                <Table.Th>{t("users.fullName")}</Table.Th>
                <Table.Th>{t("users.role")}</Table.Th>
                <Table.Th>{t("users.plants")}</Table.Th>
                <Table.Th>{t("plants.status")}</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {shown.map((u) => (
                <Table.Tr key={u.id}>
                  <Table.Td>
                    <Text ff="monospace">{u.username}</Text>
                  </Table.Td>
                  <Table.Td>{u.full_name}</Table.Td>
                  <Table.Td>{t(`roles.${u.role}`)}</Table.Td>
                  <Table.Td>
                    {u.role === "admin" ? (
                      <Text size="sm" c="dimmed">
                        {t("users.allPlants")}
                      </Text>
                    ) : (
                      <Group gap={4}>
                        {u.plants.map((p) => (
                          <Badge key={p.id} variant="outline" title={p.name}>
                            {p.code}
                          </Badge>
                        ))}
                      </Group>
                    )}
                  </Table.Td>
                  <Table.Td>
                    <Badge color={u.active ? "green" : "gray"} variant="light">
                      {u.active ? t("plants.active") : t("plants.inactive")}
                    </Badge>
                  </Table.Td>
                  <Table.Td>
                    <Group gap="xs" justify="flex-end" wrap="nowrap">
                      <Button size="xs" variant="subtle" onClick={() => open(() => setEditing(u))}>
                        {t("users.edit")}
                      </Button>
                      <Button size="xs" variant="subtle" onClick={() => open(() => setResetting(u))}>
                        {t("users.resetPassword")}
                      </Button>
                      {u.deletable && (
                        <Button size="xs" variant="subtle" color="red" onClick={() => open(() => setDeleting(u))}>
                          {t("common.delete")}
                        </Button>
                      )}
                    </Group>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </TableScroll>
      )}

      {editing && <UserForm user={editing === "new" ? undefined : editing} onClose={() => setEditing(null)} />}
      {deleting && (
        <ConfirmDeleteModal
          title={t("users.deleteTitle", { username: deleting.username })}
          warning={t("users.deleteWarning", { username: deleting.username })}
          onConfirm={async () => {
            await remove.mutateAsync(deleting.id);
            setNotice(t("users.deleted", { username: deleting.username }));
          }}
          onClose={() => setDeleting(null)}
        />
      )}
      {resetting && (
        <ResetPasswordForm
          user={resetting}
          onClose={() => setResetting(null)}
          onDone={() => {
            setNotice(t("users.resetDone", { username: resetting.username }));
            setResetting(null);
          }}
        />
      )}
    </Stack>
  );
}
