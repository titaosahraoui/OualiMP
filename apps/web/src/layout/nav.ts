import {
  IconBuildingFactory2,
  IconBuildingStore,
  IconCash,
  IconChartBar,
  IconClipboardCheck,
  IconClipboardList,
  IconFileText,
  IconHistory,
  IconLock,
  IconPackage,
  IconPlus,
  IconReceipt,
  IconShieldLock,
  IconSteeringWheel,
  IconTag,
  IconTruck,
  IconTruckDelivery,
  IconUsers,
  IconUserCog,
  type Icon,
} from "../icons";

import type { Role } from "../auth/AuthProvider";

/** `label` is an i18n key. */
export type NavItem = { to: string; label: string; icon: Icon };
/** A titled group of entries; `label` is an i18n key, or absent for an untitled group. */
export type NavSection = { label?: string; items: NavItem[] };

const DASHBOARD: NavItem = { to: "/admin/dashboard", label: "nav.dashboard", icon: IconChartBar };
const ORDERS: NavItem = { to: "/orders", label: "nav.orders", icon: IconClipboardList };
const NEW_ORDER: NavItem = { to: "/orders/new", label: "nav.newOrder", icon: IconPlus };
const CLIENTS: NavItem = { to: "/customers", label: "nav.customers", icon: IconUsers };
const GATE: NavItem = { to: "/gate", label: "nav.gate", icon: IconTruckDelivery };
const CASH_DESK: NavItem = { to: "/cash/deposits/new", label: "nav.cashDesk", icon: IconCash };
const CONFIRMATIONS: NavItem = { to: "/cash/orders", label: "nav.confirmations", icon: IconClipboardCheck };
const DEPOSITS_TODAY: NavItem = { to: "/cash/deposits", label: "nav.depositsToday", icon: IconReceipt };
const DEPOSITS: NavItem = { ...DEPOSITS_TODAY, label: "nav.deposits" };
const CASH_CLOSING: NavItem = { to: "/cash/closing", label: "nav.cashClosing", icon: IconLock };
const CLOSINGS: NavItem = { to: "/cash/closings", label: "nav.closings", icon: IconHistory };
const FLEET: NavSection = {
  label: "navSection.fleet",
  items: [
    { to: "/fleet/vehicles", label: "nav.vehicles", icon: IconTruck },
    { to: "/fleet/drivers", label: "nav.drivers", icon: IconSteeringWheel },
    { to: "/fleet/lessors", label: "nav.lessors", icon: IconBuildingStore },
    { to: "/fleet/figures", label: "nav.fleetFigures", icon: IconChartBar },
  ],
};
const ADMIN_ONLY: NavItem[] = [
  { to: "/admin/plants", label: "nav.plants", icon: IconBuildingFactory2 },
  { to: "/admin/users", label: "nav.users", icon: IconUserCog },
  { to: "/admin/catalogue", label: "nav.catalogue", icon: IconPackage },
  { to: "/admin/price-lists", label: "nav.priceLists", icon: IconTag },
  { to: "/admin/ceilings", label: "nav.ceilings", icon: IconShieldLock },
  { to: "/admin/audit", label: "nav.audit", icon: IconFileText },
];

const SALES: NavSection = { label: "navSection.sales", items: [ORDERS, NEW_ORDER, CLIENTS] };

/** Menu sections for a role; an empty list means no menu is shown. */
/** From this many titled sections on, titled sections collapse so the whole menu fits a laptop screen. */
export const COLLAPSE_FROM = 3;

export function navSectionsFor(role: Role): NavSection[] {
  switch (role) {
    case "commercial_agent":
      return [SALES];
    case "cashier":
      return [{ label: "navSection.cash", items: [CASH_DESK, CONFIRMATIONS, DEPOSITS_TODAY, CASH_CLOSING, CLOSINGS] }, { label: "navSection.sales", items: [CLIENTS] }];
    case "manager":
      return [SALES, { label: "navSection.cash", items: [DEPOSITS, CLOSINGS] }, FLEET];
    case "gate_guard":
      return [{ items: [GATE] }];
    case "admin":
      return [
        { items: [DASHBOARD] },
        SALES,
        { label: "navSection.cash", items: [CASH_DESK, CONFIRMATIONS, DEPOSITS_TODAY, CASH_CLOSING, CLOSINGS] },
        { label: "navSection.plant", items: [GATE] },
        FLEET,
        { label: "navSection.admin", items: ADMIN_ONLY },
      ];
    default:
      return [];
  }
}

/** Every entry for a role, in menu order. */
export function navFor(role: Role): NavItem[] {
  return navSectionsFor(role).flatMap((s) => s.items);
}
