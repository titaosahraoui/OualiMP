import "@mantine/core/styles.css";
import "./i18n";

import { MantineProvider, Text } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { BrowserRouter, Navigate, Outlet, Route, Routes } from "react-router-dom";

import { AuditPage } from "./admin/AuditPage";
import { CeilingsPage } from "./admin/CeilingsPage";
import { PlantsPage } from "./admin/PlantsPage";
import { UsersPage } from "./admin/UsersPage";
import { AuthProvider } from "./auth/AuthProvider";
import { LoginPage } from "./auth/LoginPage";
import { RequireAuth } from "./auth/RequireAuth";
import { HomePage } from "./home/HomePage";
import { AppShell } from "./layout/AppShell";

function ComingSoon() {
  const { t } = useTranslation();
  return <Text c="dimmed">{t("pages.comingSoon")}</Text>;
}

export function App() {
  const [queryClient] = useState(() => new QueryClient());
  return (
    <MantineProvider defaultColorScheme="auto">
      <QueryClientProvider client={queryClient}>
        <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
          <AuthProvider>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
              <Route
                element={
                  <RequireAuth>
                    <AppShell />
                  </RequireAuth>
                }
              >
                <Route index element={<HomePage />} />
                <Route
                  path="admin"
                  element={
                    <RequireAuth roles={["admin"]}>
                      <Outlet />
                    </RequireAuth>
                  }
                >
                  <Route path="plants" element={<PlantsPage />} />
                  <Route path="users" element={<UsersPage />} />
                  <Route path="audit" element={<AuditPage />} />
                  <Route path="ceilings" element={<CeilingsPage />} />
                  <Route path="*" element={<ComingSoon />} />
                </Route>
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </AuthProvider>
        </BrowserRouter>
      </QueryClientProvider>
    </MantineProvider>
  );
}
