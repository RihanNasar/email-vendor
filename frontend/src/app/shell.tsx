import { useEffect, useState, type ReactNode } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  BarChart3, Bot, Building2, CheckSquare, ChevronDown, FileText, Inbox, LogOut, Menu as MenuIcon, Monitor, Moon, Plus, Receipt, Search,
  Settings, Ship, Sun, Sunrise, Truck, Users, type LucideIcon,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { NAME } from "@/lib/brand";
import { call, client, session } from "@/api/client";
import { keys, useAction, useMe } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { useShortcuts } from "@/lib/shortcuts";
import { setTheme, useTheme } from "@/lib/theme";
import { Avatar, Drawer, IconButton, Menu, MenuItem, MenuLabel, MenuSeparator } from "@/ui";
import { countJobs } from "@/features/desk/queue";
import { CommandPalette } from "./command-palette";
import { ShortcutSheet } from "./shortcut-sheet";

interface Item { to: string; label: string; icon: LucideIcon; badge?: "today" | "inbox"; key?: string }

/** Four places cover a normal day. The rest stands behind them, or under More where there is no room. */
const MAIN: Item[] = [
  { to: "/", label: "Today", icon: Sunrise, badge: "today", key: "1" },
  { to: "/inbox", label: "Inbox", icon: Inbox, badge: "inbox", key: "2" },
  { to: "/quotes", label: "Quotes", icon: FileText, key: "3" },
  { to: "/shipments", label: "Shipments", icon: Ship, key: "4" },
];
const RECORDS: Item[] = [
  { to: "/invoices", label: "Invoices", icon: Receipt, key: "5" },
  { to: "/vendors", label: "Vendors", icon: Truck, key: "6" },
  { to: "/customers", label: "Customers", icon: Building2, key: "7" },
  { to: "/reports", label: "Reports", icon: BarChart3, key: "8" },
];
const APPROVALS: Item = { to: "/approvals", label: "Outgoing mail", icon: CheckSquare };
const AGENTS: Item = { to: "/agents", label: "Agents", icon: Bot };
const SETTINGS: Item = { to: "/settings", label: "Settings", icon: Settings };
const CLIENTS: Item = { to: "/clients", label: "Clients", icon: Users };

const ALSO = [...RECORDS, AGENTS];
/** What people start by hand, from any page. */
const START: [string, string, LucideIcon, "quotes" | "shipments" | "invoices" | "contacts"][] = [
  ["Quote from a message", "/quotes?new=1", FileText, "quotes"], ["Shipment", "/shipments?new=1", Ship, "shipments"], ["Invoice", "/invoices?new=1", Receipt, "invoices"],
  ["Vendor", "/vendors?new=1", Truck, "contacts"], ["Customer", "/customers?new=1", Building2, "contacts"],
];

/** Our mark is a signal flag on its mast, which is nearly a P. */
export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2 font-head text-[19px] leading-none", className)}>
      <svg viewBox="0 0 24 24" className="size-[1.15em] shrink-0" aria-hidden>
        <path d="M5 3v18.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
        <path d="M8 3h13.2l-4.3 5.2 4.3 5.2H8z" fill="currentColor" />
      </svg>
      {NAME}
    </span>
  );
}

function useBadges() {
  const counts = useQuery({ queryKey: [...keys.threads, "counts"], queryFn: () => call(client.GET("/api/v1/threads/counts")), refetchInterval: 30_000 }).data;
  const desk = useQuery({ queryKey: keys.desk, queryFn: () => call(client.GET("/api/v1/desk")), refetchInterval: 60_000 }).data;
  return { today: desk ? countJobs(desk) : 0, inbox: counts?.needs_reply ?? 0 };
}

/** Only words. The one you are on is ink with a line under it. */
const topLink = (on: boolean) => cn("relative flex h-10 items-center gap-1.5 rounded-sm px-2.5 text-base transition-colors after:absolute after:inset-x-2.5 after:bottom-1 after:h-px", on ? "text-ink after:bg-ink" : "text-muted hover:text-ink");

function TopLink({ item, count }: { item: Item; count?: number }) {
  return (
    <NavLink to={item.to} end={item.to === "/"} className={({ isActive }) => topLink(isActive)}>
      {item.label}{!!count && <Count n={count} />}
    </NavLink>
  );
}

const Count = ({ n, className }: { n: number; className?: string }) => <span className={cn("num text-xs text-muted", className)}>{n > 99 ? "99+" : n}</span>;

function DrawerLink({ item, onClick }: { item: Item; onClick: () => void }) {
  return (
    <NavLink to={item.to} onClick={onClick} className={({ isActive }) => cn("flex h-12 items-center gap-3.5 rounded px-3 text-md font-medium", isActive ? "bg-sunken" : "hover:bg-sunken")}>
      <item.icon className="size-5 text-muted" aria-hidden />{item.label}
    </NavLink>
  );
}

export function signOut() {
  session.clear();
  window.dispatchEvent(new Event("fp-signed-out"));
}

function AccountMenu({ wide }: { wide?: boolean }) {
  const me = useMe().data;
  const theme = useTheme();
  const navigate = useNavigate();
  const change = useAction({ run: (workspace_id: number) => call(client.POST("/api/v1/auth/switch", { body: { workspace_id } })), onDone: (r) => session.enter(r.token) });
  if (!me) return null;
  const admin = me.platform_admin && !me.support;
  return (
    <Menu align={wide ? "start" : "end"} trigger={
      <button type="button" aria-label={`${me.user.name}, ${me.workspace.name}. Account`} className={cn("flex h-10 items-center gap-2 rounded-full px-1.5 text-left", wide ? "h-12 w-full hover:bg-sunken" : "hover:bg-sunken")}>
        <Avatar name={me.user.name} size={28} />
        {wide && (
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-medium leading-tight">{me.user.name}</span>
            <span className="block truncate text-xs text-muted">{me.workspace.name}</span>
          </span>
        )}
      </button>
    }>
      {!wide && <MenuLabel>{me.user.name}, {me.workspace.name}</MenuLabel>}
      {!me.support && me.workspaces.length > 1 && (
        <>
          <MenuLabel>Work for</MenuLabel>
          {me.workspaces.map((w) => <MenuItem key={w.id} icon={<Building2 />} checked={w.id === me.workspace.id} onSelect={() => { if (w.id !== me.workspace.id) change.mutate(w.id); }}>{w.name}</MenuItem>)}
          <MenuSeparator />
        </>
      )}
      {!wide && (
        <>
          <MenuItem icon={<CheckSquare />} onSelect={() => navigate("/approvals")}>Outgoing mail</MenuItem>
          <MenuItem icon={<Settings />} onSelect={() => navigate("/settings")}>Settings</MenuItem>
          {admin && <MenuItem icon={<Users />} onSelect={() => navigate("/clients")}>Clients</MenuItem>}
          <MenuSeparator />
        </>
      )}
      <MenuLabel>Appearance</MenuLabel>
      <MenuItem icon={<Monitor />} checked={theme === "system"} onSelect={() => setTheme("system")}>Match my device</MenuItem>
      <MenuItem icon={<Sun />} checked={theme === "light"} onSelect={() => setTheme("light")}>Light</MenuItem>
      <MenuItem icon={<Moon />} checked={theme === "dark"} onSelect={() => setTheme("dark")}>Dark</MenuItem>
      <MenuSeparator />
      <MenuItem icon={<Settings />} onSelect={() => navigate("/settings/account")}>My account</MenuItem>
      <MenuItem icon={<LogOut />} onSelect={signOut}>Sign out</MenuItem>
    </Menu>
  );
}

/** What is needed now and then, not every hour. */
function MoreMenu() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const all = ALSO;
  const here = all.find((r) => pathname.startsWith(r.to));
  return (
    <Menu align="start" trigger={<button type="button" className={topLink(Boolean(here))}>{here?.label ?? "More"}<ChevronDown className="size-3.5" aria-hidden /></button>}>
      {all.map((r) => <MenuItem key={r.to} icon={<r.icon />} onSelect={() => navigate(r.to)}>{r.label}</MenuItem>)}
    </Menu>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const [palette, setPalette] = useState(false);
  const [sheet, setSheet] = useState(false);
  const [more, setMore] = useState(false);
  const badges = useBadges();
  const navigate = useNavigate();
  const location = useLocation();
  const me = useMe().data;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPalette((v) => !v); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  useShortcuts({
    "?": () => setSheet(true), "/": () => setPalette(true),
    ...Object.fromEntries([...MAIN, ...RECORDS].map((i) => [i.key!, () => navigate(i.to)])),
  });
  // The server refuses everything else until a temporary password is replaced.
  useEffect(() => {
    if (me?.user.must_change_password && location.pathname !== "/settings/account") navigate("/settings/account", { replace: true });
  }, [me, location.pathname, navigate]);

  // Something opened on a phone needs the whole screen.
  const immersive = /^\/inbox\/\d+/.test(location.pathname) || (location.pathname === "/" && new URLSearchParams(location.search).has("do"));
  const start = START.filter(([, , , needs]) => me?.permissions.includes(needs));
  const admin = me?.platform_admin && !me.support;
  const mac = /Mac|iPhone|iPad/.test(navigator.platform);

  return (
    <div className="flex h-dvh flex-col overflow-hidden">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-panel focus:px-3 focus:py-2">Skip to content</a>
      {me?.support && (
        <div role="status" className="flex min-h-10 flex-wrap items-center justify-center gap-x-4 gap-y-1 bg-flag px-4 py-1.5 text-sm font-medium text-flag-ink">
          <span>You are looking into {me.workspace.name}. View only, and they can see that you did.</span>
          <button type="button" className="rounded-sm underline underline-offset-2 hover:no-underline" onClick={() => session.leave()}>Leave</button>
        </div>
      )}
      {me?.plan.ended && !me.support && (
        <div role="status" className="flex min-h-12 flex-wrap items-center justify-center gap-x-4 gap-y-1 bg-ink px-4 py-2 text-ground">
          <span>{me.plan.key === "trial" ? "Your free trial has ended" : "Your subscription has ended"}. Everything is still here, but nothing can be changed and no mail moves.</span>
          <NavLink to="/settings/billing" className="rounded-sm font-medium underline underline-offset-[3px]">Choose a plan</NavLink>
        </div>
      )}
      <header className="hidden h-[72px] shrink-0 items-center gap-5 border-b border-line bg-panel px-6 lg:flex xl:px-8">
        <NavLink to="/" className="inline-flex shrink-0 rounded-sm" aria-label={`${NAME}, go to today`}><Logo /></NavLink>
        <nav aria-label="Main" className="flex items-center xl:gap-0.5">
          {MAIN.map((i) => <TopLink key={i.to} item={i} count={i.badge && badges[i.badge]} />)}
          <span aria-hidden className="mx-2 hidden h-5 w-px bg-line xl:block" />
          <span className="hidden items-center xl:flex">{ALSO.map((i) => <TopLink key={i.to} item={i} />)}</span>
          <span className="xl:hidden"><MoreMenu /></span>
        </nav>
        <div className="flex min-w-0 flex-1 items-center justify-end gap-2">
          {me && !me.plan.ended && (me.plan.payment_failed || (me.plan.trial_days_left != null && me.plan.trial_days_left <= 7)) && (
            <NavLink to="/settings/billing" className={cn("mr-2 flex h-8 items-center rounded-full px-2 text-sm hover:text-ink", me.plan.payment_failed ? "text-over" : "text-muted")}>{me.plan.payment_failed ? "Payment failed" : me.plan.trial_days_left === 1 ? "Last day of your trial" : `${me.plan.trial_days_left} days left in your trial`}</NavLink>
          )}
          {me && !me.mailbox_connected && me.has_data && me.permissions.includes("manage") && (
            <NavLink to="/settings/mailbox" title="No mailbox is connected, so mail is not coming in or going out" className="flex h-8 shrink-0 items-center gap-2 rounded-full px-2 text-sm text-muted hover:text-ink"><span aria-hidden className="size-1.5 rounded-full bg-flag" /><span className="min-[1600px]:hidden">No mailbox</span><span className="hidden min-[1600px]:inline">Connect a mailbox</span></NavLink>
          )}
          <button type="button" onClick={() => setPalette(true)} className="hidden h-10 w-52 items-center gap-2.5 rounded-full border border-line bg-ground px-4 text-left text-muted transition-colors hover:border-edge hover:text-ink min-[1440px]:flex"><Search className="size-4" aria-hidden /><span className="flex-1">Search or ask</span><span className="text-xs">{mac ? "⌘ K" : "Ctrl K"}</span></button>
          <span className="min-[1440px]:hidden"><IconButton label="Search or ask" shortcut={mac ? "⌘ K" : "Ctrl K"} onClick={() => setPalette(true)}><Search /></IconButton></span>
          {start.length > 0 && (
            <Menu trigger={<button type="button" className="flex h-10 shrink-0 items-center gap-1.5 rounded-full bg-ink pl-3.5 pr-4 text-ground transition-colors hover:bg-action-hover"><Plus className="size-4" aria-hidden />New</button>}>
              {start.map(([label, to, Icon]) => <MenuItem key={to} icon={<Icon />} onSelect={() => navigate(to)}>{label}</MenuItem>)}
            </Menu>
          )}
          <AccountMenu />
        </div>
      </header>
      <main id="main" tabIndex={-1} className="scroll-thin min-h-0 flex-1 overflow-y-auto focus-visible:ring-0">{children}</main>
      {!immersive && (
        <nav aria-label="Main" className="grid shrink-0 grid-cols-5 border-t border-line bg-ground pb-[env(safe-area-inset-bottom)] lg:hidden">
          {MAIN.map((i) => (
            <NavLink key={i.to} to={i.to} end={i.to === "/"} className={({ isActive }) => cn("relative flex h-[62px] flex-col items-center justify-center gap-1 text-xs focus-visible:ring-inset focus-visible:ring-offset-0", isActive ? "font-medium text-ink" : "text-muted")}>
              <i.icon className="size-[22px] stroke-[1.5]" aria-hidden />{i.label}
              {!!(i.badge && badges[i.badge]) && <Count n={badges[i.badge]} className="absolute left-1/2 top-1.5 ml-3.5 text-[11px] leading-4" />}
            </NavLink>
          ))}
          <button type="button" onClick={() => setMore(true)} className="flex h-[62px] flex-col items-center justify-center gap-1 text-xs text-muted"><MenuIcon className="size-[22px] stroke-[1.5]" aria-hidden />More</button>
        </nav>
      )}

      <Drawer open={more} onOpenChange={setMore} title="More">
        <div className="-mx-2 flex min-h-full flex-col gap-0.5">
          <button type="button" onClick={() => { setMore(false); setPalette(true); }} className="mb-3 flex h-12 items-center gap-3.5 rounded bg-sunken px-3 text-md font-medium"><Search className="size-5 text-muted" aria-hidden />Search or ask</button>
          {[...RECORDS, APPROVALS, AGENTS, SETTINGS, ...(admin ? [CLIENTS] : [])].map((i) => <DrawerLink key={i.to} item={i} onClick={() => setMore(false)} />)}
          <div className="mt-auto pt-6"><AccountMenu wide /></div>
        </div>
      </Drawer>
      <CommandPalette open={palette} onOpenChange={setPalette} />
      <ShortcutSheet open={sheet} onOpenChange={setSheet} />
    </div>
  );
}
