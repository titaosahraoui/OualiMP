import "@mantine/core/styles.css";
import "@mantine/charts/styles.css";
import "@mantine/dates/styles.css";
import "./native.css";
import "dayjs/locale/fr";
import "./i18n";

import { MantineProvider, Text } from "@mantine/core";
import { DatesProvider } from "@mantine/dates";
import { PersistQueryClientProvider } from "@tanstack/react-query-persist-client";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { BrowserRouter, Navigate, Outlet, Route, Routes } from "react-router-dom";

import { createQueryClient } from "./api/queryClient";
import { AuditPage } from "./admin/AuditPage";
import { CataloguePage } from "./admin/CataloguePage";
import { CeilingsPage } from "./admin/CeilingsPage";
import { ApprovalsPage } from "./approvals/ApprovalsPage";
import { PriceListsPage } from "./admin/PriceListsPage";
import { PlantsPage } from "./admin/PlantsPage";
import { UsersPage } from "./admin/UsersPage";
import { ClosingPage } from "./cash/ClosingPage";
import { ClosingsPage } from "./cash/ClosingsPage";
import { CashDeskPage } from "./cash/CashDeskPage";
import { DepositPage } from "./cash/DepositPage";
import { DepositsPage } from "./cash/DepositsPage";
import { ReceiptPage } from "./cash/ReceiptPage";
import { AuthProvider } from "./auth/AuthProvider";
import { LoginPage } from "./auth/LoginPage";
import { RequireAuth } from "./auth/RequireAuth";
import { CustomerPage } from "./customers/CustomerPage";
import { CustomersPage } from "./customers/CustomersPage";
import { DriversPage } from "./fleet/DriversPage";
import { FleetFiguresPage } from "./fleet/FleetFiguresPage";
import { LessorsPage } from "./fleet/LessorsPage";
import { VehiclesPage } from "./fleet/VehiclesPage";
import { GatePage } from "./gate/GatePage";
import { DashboardPage } from "./dashboard/DashboardPage";
import { HomePage } from "./home/HomePage";
import { AppShell } from "./layout/AppShell";
import { persistOptions } from "./offline/persist";
import { UpdatePrompt } from "./offline/UpdatePrompt";
import { theme } from "./theme";
import { OrderForm } from "./orders/OrderForm";
import { OrderSheetPage } from "./orders/OrderSheetPage";
import { OrderPage } from "./orders/OrderPage";
import { OrdersPage } from "./orders/OrdersPage";
import { DeliveryNotePage } from "./withdrawals/DeliveryNotePage";

function ComingSoon() {
  const { t } = useTranslation();
  return <Text c="dimmed">{t("pages.comingSoon")}</Text>;
}

export function App() {
  const [queryClient] = useState(() => createQueryClient());
  return (
    <MantineProvider theme={theme} defaultColorScheme="auto">
      <DatesProvider settings={{ locale: "fr" }}>
        <PersistQueryClientProvider client={queryClient} persistOptions={persistOptions}>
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
                    element={
                      <RequireAuth roles={["commercial_agent", "cashier", "manager", "admin"]}>
                        <Outlet />
                      </RequireAuth>
                    }
                  >
                    <Route path="customers" element={<CustomersPage />} />
                    <Route path="customers/:id" element={<CustomerPage />} />
                  </Route>
                  <Route
                    path="orders"
                    element={
                      <RequireAuth roles={["commercial_agent", "cashier", "manager", "admin"]}>
                        <Outlet />
                      </RequireAuth>
                    }
                  >
                    <Route index element={<OrdersPage />} />
                    <Route path=":id" element={<OrderPage />} />
                    <Route path=":id/print" element={<OrderSheetPage />} />
                    <Route
                      path="new"
                      element={
                        <RequireAuth roles={["commercial_agent", "manager", "admin"]}>
                          <OrderForm />
                        </RequireAuth>
                      }
                    />
                  </Route>
                  <Route
                    path="withdrawals/:id/note"
                    element={
                      <RequireAuth roles={["commercial_agent", "cashier", "manager", "gate_guard", "admin"]}>
                        <DeliveryNotePage />
                      </RequireAuth>
                    }
                  />
                  <Route
                    path="gate"
                    element={
                      <RequireAuth roles={["gate_guard", "admin"]}>
                        <GatePage />
                      </RequireAuth>
                    }
                  />
                  <Route
                    path="cash"
                    element={
                      <RequireAuth roles={["cashier", "manager", "admin"]}>
                        <Outlet />
                      </RequireAuth>
                    }
                  >
                    <Route index element={<CashDeskPage />} />
                    <Route path="orders" element={<Navigate to="/cash" replace />} />
                    <Route path="deposits" element={<DepositsPage />} />
                    <Route path="receipts/:id" element={<ReceiptPage />} />
                    <Route path="order-receipts/:id" element={<ReceiptPage kind="order" />} />
                    <Route path="refund-receipts/:id" element={<ReceiptPage kind="refund" />} />
                    <Route path="closings" element={<ClosingsPage />} />
                    <Route
                      element={
                        <RequireAuth roles={["cashier", "admin"]}>
                          <Outlet />
                        </RequireAuth>
                      }
                    >
                      <Route path="deposits/new" element={<DepositPage />} />
                      <Route path="closing" element={<ClosingPage />} />
                    </Route>
                  </Route>
                  <Route
                    path="fleet"
                    element={
                      <RequireAuth roles={["manager", "admin"]}>
                        <Outlet />
                      </RequireAuth>
                    }
                  >
                    <Route path="vehicles" element={<VehiclesPage />} />
                    <Route path="drivers" element={<DriversPage />} />
                    <Route path="lessors" element={<LessorsPage />} />
                    <Route path="figures" element={<FleetFiguresPage />} />
                  </Route>
                  <Route
                    path="admin"
                    element={
                      <RequireAuth roles={["admin"]}>
                        <Outlet />
                      </RequireAuth>
                    }
                  >
                    <Route path="dashboard" element={<DashboardPage />} />
                    <Route path="approvals" element={<ApprovalsPage />} />
                    <Route path="plants" element={<PlantsPage />} />
                    <Route path="users" element={<UsersPage />} />
                    <Route path="audit" element={<AuditPage />} />
                    <Route path="catalogue" element={<CataloguePage />} />
                    <Route path="price-lists" element={<PriceListsPage />} />
                    <Route path="ceilings" element={<CeilingsPage />} />
                    <Route path="*" element={<ComingSoon />} />
                  </Route>
                </Route>
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </AuthProvider>
            <UpdatePrompt />
          </BrowserRouter>
        </PersistQueryClientProvider>
      </DatesProvider>
    </MantineProvider>
  );
}
