import { useEffect, useState, type ReactNode } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  BarChart3, Bot, Building2, CheckSquare, ChevronDown, FileText, Inbox, LogOut, Menu as MenuIcon, Monitor, Moon, Receipt, Search,
  Settings, Ship, Sun, Sunrise, Truck, Users, type LucideIcon,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { call, client, session } from "@/api/client";
import { keys, useAction, useMe } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { useShortcuts } from "@/lib/shortcuts";
import { setTheme, useTheme } from "@/lib/theme";
import { Avatar, Drawer, Kbd, Menu, MenuItem, MenuLabel, MenuSeparator } from "@/ui";
import { countJobs } from "@/features/desk/queue";
import { CommandPalette } from "./command-palette";
import { ShortcutSheet } from "./shortcut-sheet";

interface Item { to: string; label: string; icon: LucideIcon; badge?: "today" | "inbox"; key?: string }

/** The work, in the order it happens: hear, price, move, pay. */
const MAIN: Item[] = [
  { to: "/", label: "Today", icon: Sunrise, badge: "today", key: "1" },
  { to: "/inbox", label: "Inbox", icon: Inbox, badge: "inbox", key: "2" },
  { to: "/quotes", label: "Quotes", icon: FileText, key: "3" },
  { to: "/shipments", label: "Shipments", icon: Ship, key: "4" },
  { to: "/invoices", label: "Invoices", icon: Receipt, key: "5" },
];
const RECORDS: Item[] = [
  { to: "/vendors", label: "Vendors", icon: Truck, key: "6" },
  { to: "/customers", label: "Customers", icon: Building2, key: "7" },
  { to: "/reports", label: "Reports", icon: BarChart3, key: "8" },
];
const APPROVALS: Item = { to: "/approvals", label: "Outgoing mail", icon: CheckSquare };
const AGENTS: Item = { to: "/agents", label: "Agents", icon: Bot };
const SETTINGS: Item = { to: "/settings", label: "Settings", icon: Settings };
const CLIENTS: Item = { to: "/clients", label: "Clients", icon: Users };

/** Our mark is the magenta flare that stands for a light on a nautical chart. */
export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2 font-head text-[21px] leading-none", className)}>
      <svg viewBox="0 0 24 24" className="size-[1.15em] shrink-0" aria-hidden>
        <path d="M8.2 15.8C11 8.2 16.5 3 21.6 2.4C21 7.5 15.8 13 8.2 15.8Z" className="fill-action" />
        <circle cx="5.6" cy="18.4" r="3.1" fill="none" stroke="currentColor" strokeWidth="2.4" />
      </svg>
      FortunePro
    </span>
  );
}

function useBadges() {
  const counts = useQuery({ queryKey: [...keys.threads, "counts"], queryFn: () => call(client.GET("/api/v1/threads/counts")), refetchInterval: 30_000 }).data;
  const desk = useQuery({ queryKey: keys.desk, queryFn: () => call(client.GET("/api/v1/desk")), refetchInterval: 60_000 }).data;
  return { today: desk ? countJobs(desk) : 0, inbox: counts?.needs_reply ?? 0 };
}

const ring = "focus-visible:ring-hull-ink focus-visible:ring-offset-hull";

function TopLink({ item, count, className }: { item: Item; count?: number; className?: string }) {
  return (
    <NavLink to={item.to} end={item.to === "/"} className={({ isActive }) => cn("flex h-10 items-center gap-2 rounded px-3 text-md font-semibold transition-colors", ring, isActive ? "bg-hull-ink text-hull" : "text-hull-ink/80 hover:bg-hull-deep hover:text-hull-ink", className)}>
      {({ isActive }) => <>{item.label}{!!count && <Count n={count} today={item.badge === "today"} active={isActive} />}</>}
    </NavLink>
  );
}

/** Yellow means people are waiting for you. The inbox number is only information. */
const Count = ({ n, today, active, className }: { n: number; today?: boolean; active?: boolean; className?: string }) => (
  <span className={cn("num grid h-5 min-w-5 place-items-center rounded-full px-1.5 text-xs font-bold", today ? "bg-flag text-flag-ink" : active ? "bg-hull/25 text-hull" : "bg-hull-ink/10 text-hull-ink", className)}>{n > 99 ? "99+" : n}</span>
);

function DrawerLink({ item, onClick }: { item: Item; onClick: () => void }) {
  return (
    <NavLink to={item.to} onClick={onClick} className={({ isActive }) => cn("flex h-12 items-center gap-3.5 rounded px-3 text-md font-medium", isActive ? "bg-hull text-hull-ink" : "hover:bg-sunken")}>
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
      <button type="button" aria-label={`${me.user.name}, ${me.workspace.name}. Account`} className={cn("flex h-10 items-center gap-2 rounded pl-1.5 pr-2 text-left", wide ? "h-12 w-full hover:bg-sunken" : cn("hover:bg-hull-deep", ring))}>
        <Avatar name={me.user.name} size={28} className={wide ? undefined : "bg-hull-ink text-hull"} />
        <span className={cn("min-w-0", wide ? "flex-1" : "hidden max-w-36 min-[1440px]:block")}>
          <span className="block truncate text-sm font-semibold leading-tight">{me.user.name}</span>
          <span className={cn("block truncate text-xs", wide ? "text-muted" : "text-hull-muted")}>{me.workspace.name}</span>
        </span>
        <ChevronDown className="size-4 shrink-0 opacity-60" aria-hidden />
      </button>
    }>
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

/** Records that do not fit beside the daily work on a smaller laptop. */
function MoreMenu() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const here = RECORDS.find((r) => pathname.startsWith(r.to));
  return (
    <Menu align="start" trigger={
      <button type="button" className={cn("flex h-10 items-center gap-1 rounded px-3 text-md font-semibold xl:hidden", ring, here ? "bg-hull-ink text-hull" : "text-hull-ink/80 hover:bg-hull-deep")}>{here?.label ?? "More"}<ChevronDown className="size-4" aria-hidden /></button>
    }>
      {RECORDS.map((r) => <MenuItem key={r.to} icon={<r.icon />} onSelect={() => navigate(r.to)}>{r.label}</MenuItem>)}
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
      {me && !me.mailbox_connected && me.has_data && me.permissions.includes("manage") && (
        <NavLink to="/settings/mailbox" className="flex min-h-9 items-center justify-center gap-2 bg-hull-ink px-4 py-1.5 text-center text-sm text-ground hover:underline">
          <span aria-hidden className="size-2 shrink-0 rounded-full bg-flag" /><span>No mailbox is connected, so mail is not coming in or going out. <span className="font-semibold underline underline-offset-2">Connect one</span></span>
        </NavLink>
      )}
      <header className="hidden h-[68px] shrink-0 items-center gap-1 border-b border-hull-deep bg-hull px-5 text-hull-ink lg:flex xl:px-8">
        <NavLink to="/" className={cn("mr-3 rounded xl:mr-6", ring)} aria-label="FortunePro, go to today"><Logo /></NavLink>
        <nav aria-label="Main" className="flex items-center gap-0.5">
          {MAIN.map((i) => <TopLink key={i.to} item={i} count={i.badge && badges[i.badge]} />)}
          {RECORDS.map((i) => <TopLink key={i.to} item={i} className="hidden xl:flex" />)}
          <MoreMenu />
        </nav>
        <span className="flex-1" />
        <button type="button" onClick={() => setPalette(true)} aria-label="Search or ask" className={cn("flex h-10 items-center gap-2 rounded px-2.5 text-hull-ink/80 hover:bg-hull-deep hover:text-hull-ink min-[1440px]:bg-hull-deep/60", ring)}>
          <Search className="size-[18px]" aria-hidden /><span className="hidden whitespace-nowrap min-[1440px]:inline">Search or ask</span><Kbd className="hidden whitespace-nowrap border-hull-ink/25 min-[1440px]:inline-flex">{mac ? "⌘" : "Ctrl"} K</Kbd>
        </button>
        <TopLink item={AGENTS} className="font-medium" />
        <AccountMenu />
      </header>
      <main id="main" tabIndex={-1} className="scroll-thin min-h-0 flex-1 overflow-y-auto focus-visible:ring-0">{children}</main>
      {!immersive && (
        <nav aria-label="Main" className="grid shrink-0 grid-cols-5 border-t border-hull-deep bg-hull pb-[env(safe-area-inset-bottom)] text-hull-ink lg:hidden">
          {MAIN.slice(0, 4).map((i) => (
            <NavLink key={i.to} to={i.to} end={i.to === "/"} className="group relative flex h-[60px] flex-col items-center justify-center gap-0.5 text-xs font-semibold focus-visible:ring-inset focus-visible:ring-hull-ink focus-visible:ring-offset-0">
              <span className="grid h-7 w-12 place-items-center rounded-full group-aria-[current=page]:bg-hull-ink group-aria-[current=page]:text-hull"><i.icon className="size-5" aria-hidden /></span>{i.label}
              {!!(i.badge && badges[i.badge]) && <Count n={badges[i.badge]} today={i.badge === "today"} className={cn("absolute left-1/2 top-1 ml-2 h-[18px] min-w-[18px] px-1 text-[11px]", i.badge === "inbox" && "bg-hull-ink text-hull ring-2 ring-hull")} />}
            </NavLink>
          ))}
          <button type="button" onClick={() => setMore(true)} className="flex h-[60px] flex-col items-center justify-center gap-0.5 text-xs font-semibold"><span className="grid h-7 place-items-center"><MenuIcon className="size-5" aria-hidden /></span>More</button>
        </nav>
      )}

      <Drawer open={more} onOpenChange={setMore} title="More">
        <div className="-mx-2 flex min-h-full flex-col gap-0.5">
          <button type="button" onClick={() => { setMore(false); setPalette(true); }} className="mb-3 flex h-12 items-center gap-3.5 rounded bg-sunken px-3 text-md font-medium"><Search className="size-5 text-muted" aria-hidden />Search or ask</button>
          {[MAIN[4], ...RECORDS, APPROVALS, AGENTS, SETTINGS, ...(admin ? [CLIENTS] : [])].map((i) => <DrawerLink key={i.to} item={i} onClick={() => setMore(false)} />)}
          <div className="mt-auto pt-6"><AccountMenu wide /></div>
        </div>
      </Drawer>
      <CommandPalette open={palette} onOpenChange={setPalette} />
      <ShortcutSheet open={sheet} onOpenChange={setSheet} />
    </div>
  );
}
