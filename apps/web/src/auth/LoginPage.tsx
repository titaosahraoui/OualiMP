import { Alert, Button, Center, Paper, PasswordInput, Stack, TextInput, Title } from "@mantine/core";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Navigate, useLocation } from "react-router-dom";

import { ApiError, errorMessage } from "../api/errors";
import { InstallGuide } from "../install/InstallGuide";
import { useAuth } from "./AuthProvider";

export function LoginPage() {
  const { t } = useTranslation();
  const { user, login, expired, lastUserId } = useAuth();
  const location = useLocation();
  // Captured when the login page opens: whose session ended on this screen.
  const [previousUserId] = useState(lastUserId);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (user) {
    // Only the same person goes back to where they were; anyone else starts at home
    // (on a shared plant PC the previous page may be one this user cannot open).
    const from = (location.state as { from?: string } | null)?.from;
    const target = from && (previousUserId === null || previousUserId === user.id) ? from : "/";
    return <Navigate to={target} replace />;
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(username, password);
    } catch (err) {
      setError(errorMessage(err instanceof ApiError ? err.code : "network"));
    } finally {
      setSubmitting(false);
    }
  }

  const notice = error ?? (expired ? t("errors.session_expired") : null);

  return (
    <Center mih="100vh" p="md">
      <Paper withBorder shadow="sm" p="xl" w="100%" maw={380}>
        <form onSubmit={onSubmit}>
          <Stack>
            <Title order={2}>{t("login.title")}</Title>
            {notice && (
              <Alert color={error ? "red" : "yellow"} role="alert">
                {notice}
              </Alert>
            )}
            <TextInput
              label={t("login.username")}
              autoComplete="username"
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              enterKeyHint="next"
              autoFocus
              value={username}
              onChange={(e) => setUsername(e.currentTarget.value)}
            />
            <PasswordInput
              label={t("login.password")}
              autoComplete="current-password"
              enterKeyHint="go"
              value={password}
              onChange={(e) => setPassword(e.currentTarget.value)}
            />
            <Button type="submit" loading={submitting} disabled={!username.trim() || !password}>
              {t("login.submit")}
            </Button>
            <InstallGuide variant="link" />
          </Stack>
        </form>
      </Paper>
    </Center>
  );
}
