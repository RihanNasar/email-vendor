import { BarChart3, Bot, Building2, CheckSquare, FileText, Inbox, Receipt, Ship, Sunrise, Truck, type LucideIcon } from "lucide-react";

export interface Place { to: string; label: string; icon: LucideIcon; badge?: "today" | "inbox" | "outgoing"; key?: string }
export type Badges = Record<NonNullable<Place["badge"]>, number>;

/** Four places cover a normal day. The rest stands behind them, or under More where there is no room. */
export const MAIN: Place[] = [
  { to: "/", label: "Today", icon: Sunrise, badge: "today", key: "1" },
  { to: "/inbox", label: "Inbox", icon: Inbox, badge: "inbox", key: "2" },
  { to: "/quotes", label: "Quotes", icon: FileText, key: "3" },
  { to: "/shipments", label: "Shipments", icon: Ship, key: "4" },
];
export const RECORDS: Place[] = [
  { to: "/invoices", label: "Invoices", icon: Receipt, key: "5" },
  { to: "/vendors", label: "Vendors", icon: Truck, key: "6" },
  { to: "/customers", label: "Customers", icon: Building2, key: "7" },
  { to: "/reports", label: "Reports", icon: BarChart3, key: "8" },
];
export const AGENTS: Place = { to: "/agents", label: "Agents", icon: Bot };
const OUTGOING: Place = { to: "/approvals", label: "Outgoing", icon: CheckSquare, badge: "outgoing" };
export const ALSO: Place[] = [OUTGOING, ...RECORDS, AGENTS];

export const isAt = (to: string, pathname: string) => pathname === to || (to !== "/" && pathname.startsWith(`${to}/`));
