import type { Role } from "../auth/AuthProvider";

/** `label` is an i18n key. */
export type NavItem = { to: string; label: string };

const CLIENTS: NavItem = { to: "/customers", label: "nav.customers" };
const ORDERS: NavItem = { to: "/orders", label: "nav.orders" };
const NEW_ORDER: NavItem = { to: "/orders/new", label: "nav.newOrder" };
const GATE: NavItem = { to: "/gate", label: "nav.gate" };
const CASH_DESK: NavItem[] = [
  { to: "/cash/deposits/new", label: "nav.cashDesk" },
  { to: "/cash/orders", label: "nav.confirmations" },
  { to: "/cash/deposits", label: "nav.depositsToday" },
  CLIENTS,
  { to: "/cash/closing", label: "nav.cashClosing" },
];
const MANAGER: NavItem[] = [
  ORDERS,
  NEW_ORDER,
  CLIENTS,
  { to: "/cash/deposits", label: "nav.deposits" },
  { to: "/cash/closings", label: "nav.closings" },
];
const DASHBOARD: NavItem = { to: "/admin/dashboard", label: "nav.dashboard" };
const ADMIN_ONLY: NavItem[] = [
  { to: "/admin/plants", label: "nav.plants" },
  { to: "/admin/users", label: "nav.users" },
  { to: "/admin/catalogue", label: "nav.catalogue" },
  { to: "/admin/price-lists", label: "nav.priceLists" },
  { to: "/admin/ceilings", label: "nav.ceilings" },
  { to: "/admin/audit", label: "nav.audit" },
];

/** Menu entries for a role; an empty list means no menu is shown (Gate Guard). */
export function navFor(role: Role): NavItem[] {
  switch (role) {
    case "commercial_agent":
      return [ORDERS, NEW_ORDER, CLIENTS];
    case "cashier":
      return CASH_DESK;
    case "manager":
      return MANAGER;
    case "gate_guard":
      return [GATE];
    case "admin":
      return [DASHBOARD, ORDERS, NEW_ORDER, ...CASH_DESK, { to: "/cash/closings", label: "nav.closings" }, GATE, ...ADMIN_ONLY];
    default:
      return [];
  }
}
