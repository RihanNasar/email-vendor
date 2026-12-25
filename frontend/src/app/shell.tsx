import { useEffect, useState, type ReactNode } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  BarChart3, Bot, Building2, CheckSquare, FileText, Inbox, LayoutList, LogOut, Menu as MenuIcon, Monitor, Moon, Receipt, Search,
  Settings, Ship, Sun, Truck, Users, type LucideIcon,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { call, client, session } from "@/api/client";
import { keys, useAction, useMe } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { useShortcuts } from "@/lib/shortcuts";
import { setTheme, useTheme } from "@/lib/theme";
import { Avatar, Drawer, Kbd, Menu, MenuItem, MenuLabel, MenuSeparator } from "@/ui";
import { CommandPalette } from "./command-palette";
import { ShortcutSheet } from "./shortcut-sheet";

interface Item { to: string; label: string; icon: LucideIcon; badge?: "approvals" | "inbox"; key?: string }

const MAIN: Item[] = [
  { to: "/", label: "Desk", icon: LayoutList, key: "1" },
  { to: "/inbox", label: "Inbox", icon: Inbox, badge: "inbox", key: "2" },
  { to: "/approvals", label: "Approvals", icon: CheckSquare, badge: "approvals", key: "3" },
  { to: "/quotes", label: "Quotes", icon: FileText, key: "4" },
  { to: "/shipments", label: "Shipments", icon: Ship, key: "5" },
  { to: "/invoices", label: "Invoices", icon: Receipt, key: "6" },
];
const RECORDS: Item[] = [
  { to: "/vendors", label: "Vendors", icon: Truck, key: "7" },
  { to: "/customers", label: "Customers", icon: Building2, key: "8" },
];
const FOOT: Item[] = [
  { to: "/agents", label: "Agents", icon: Bot },
  { to: "/reports", label: "Reports", icon: BarChart3 },
  { to: "/settings", label: "Settings", icon: Settings },
];

const CLIENTS: Item = { to: "/clients", label: "Clients", icon: Users };

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 font-head text-[22px] font-semibold leading-none", className)}>
      Fortune<span className="grid h-7 place-items-center rounded-[2px] border-2 border-flag px-1 text-flag">Pro</span>
    </span>
  );
}

function useBadges() {
  const me = useMe().data;
  const counts = useQuery({ queryKey: [...keys.threads, "counts"], queryFn: () => call(client.GET("/api/v1/threads/counts")), refetchInterval: 30_000 }).data;
  return { approvals: me?.pending_approvals ?? 0, inbox: counts?.needs_reply ?? 0 };
}

function NavItem({ item, count, compact, onClick }: { item: Item; count?: number; compact?: boolean; onClick?: () => void }) {
  return (
    <NavLink to={item.to} end={item.to === "/"} onClick={onClick} title={compact ? item.label : undefined}
      className={({ isActive }) => cn(
        "group relative flex h-9 items-center gap-3 rounded px-2.5 text-base font-medium transition-colors focus-visible:ring-hull-ink focus-visible:ring-offset-hull",
        isActive ? "bg-hull-deep text-hull-ink" : "text-hull-muted hover:bg-hull-deep/60 hover:text-hull-ink", compact && "lg:justify-center xl:justify-start")}>
      <item.icon className="size-[18px] shrink-0" aria-hidden />
      <span className={cn("flex-1", compact && "lg:sr-only xl:not-sr-only")}>{item.label}</span>
      {!!count && (
        <span className={cn("num grid h-5 min-w-5 place-items-center rounded-sm px-1 text-xs font-semibold", item.badge === "approvals" ? "bg-flag text-flag-ink" : "bg-hull-ink/15 text-hull-ink", compact && "lg:absolute lg:right-0.5 lg:top-0.5 lg:h-4 lg:min-w-4 lg:text-[10px] xl:static xl:h-5 xl:min-w-5 xl:text-xs")}>
          {count > 99 ? "99+" : count}
        </span>
      )}
    </NavLink>
  );
}

export function signOut() {
  session.clear();
  window.dispatchEvent(new Event("fp-signed-out"));
}

function AccountMenu({ compact }: { compact?: boolean }) {
  const me = useMe().data;
  const theme = useTheme();
  const navigate = useNavigate();
  const change = useAction({ run: (workspace_id: number) => call(client.POST("/api/v1/auth/switch", { body: { workspace_id } })), onDone: (r) => session.enter(r.token) });
  if (!me) return null;
  return (
    <Menu align="start" trigger={
      <button type="button" className="flex h-11 w-full items-center gap-2.5 rounded px-1.5 text-left hover:bg-hull-deep/60 focus-visible:ring-hull-ink focus-visible:ring-offset-hull">
        <Avatar name={me.user.name} size={28} className="bg-hull-ink text-hull" />
        <span className={cn("min-w-0 flex-1", compact && "lg:sr-only xl:not-sr-only")}>
          <span className="block truncate text-sm font-medium">{me.user.name}</span>
          <span className="block truncate text-xs text-hull-muted">{me.workspace.name}</span>
        </span>
      </button>
    }>
      {!me.support && me.workspaces.length > 1 && (
        <>
          <MenuLabel>Work for</MenuLabel>
          {me.workspaces.map((w) => <MenuItem key={w.id} icon={<Building2 />} checked={w.id === me.workspace.id} onSelect={() => { if (w.id !== me.workspace.id) change.mutate(w.id); }}>{w.name}</MenuItem>)}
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

  // An open conversation on a phone needs the whole screen.
  const immersive = /^\/inbox\/\d+/.test(location.pathname);
  const foot = me?.platform_admin && !me.support ? [CLIENTS, ...FOOT] : FOOT;
  const tabs = [MAIN[0], MAIN[1], MAIN[2], MAIN[3]];

  return (
    <div className="flex h-dvh overflow-hidden">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-panel focus:px-3 focus:py-2">Skip to content</a>
      <aside className="corrugated hidden w-[60px] shrink-0 flex-col p-2.5 lg:flex xl:w-[216px]">
        <NavLink to="/" className="mb-4 mt-1 flex h-9 items-center px-1.5 focus-visible:ring-hull-ink focus-visible:ring-offset-hull" aria-label="FortunePro, go to desk">
          <Logo className="hidden xl:inline-flex" />
          <span className="grid size-7 place-items-center rounded-[2px] border-2 border-flag font-head text-lg font-semibold text-flag xl:hidden">F</span>
        </NavLink>
        <button type="button" onClick={() => setPalette(true)} className="mb-3 flex h-9 items-center gap-3 rounded border border-hull-ink/20 bg-hull-deep/50 px-2.5 text-hull-muted hover:text-hull-ink focus-visible:ring-hull-ink focus-visible:ring-offset-hull lg:justify-center xl:justify-start" aria-label="Search or ask">
          <Search className="size-4 shrink-0" aria-hidden />
          <span className="hidden flex-1 text-left xl:block">Search or ask</span>
          <Kbd className="hidden xl:inline-flex">{/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl"} K</Kbd>
        </button>
        <nav aria-label="Main" className="scroll-thin flex min-h-0 flex-1 flex-col overflow-y-auto">
          <div className="space-y-0.5">{MAIN.map((i) => <NavItem key={i.to} item={i} compact count={i.badge && badges[i.badge]} />)}</div>
          <div className="mt-4 space-y-0.5 border-t border-hull-ink/15 pt-4">{RECORDS.map((i) => <NavItem key={i.to} item={i} compact />)}</div>
          <div className="mt-auto space-y-0.5 pt-4">{foot.map((i) => <NavItem key={i.to} item={i} compact />)}</div>
        </nav>
        <div className="mt-2 border-t border-hull-ink/15 pt-2"><AccountMenu compact /></div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {me?.support && (
          <div role="status" className="flex min-h-10 flex-wrap items-center justify-center gap-x-4 gap-y-1 bg-flag px-4 py-1.5 text-sm font-medium text-flag-ink">
            <span>You are looking into {me.workspace.name}. View only, and they can see that you did.</span>
            <button type="button" className="rounded-sm underline underline-offset-2 hover:no-underline" onClick={() => session.leave()}>Leave</button>
          </div>
        )}
        {me && !me.mailbox_connected && me.has_data && me.permissions.includes("manage") && (
          <NavLink to="/settings/mailbox" className="flex min-h-9 items-center justify-center gap-2 bg-flag px-4 py-1.5 text-center text-sm font-medium text-flag-ink hover:brightness-95">
            No mailbox is connected, so mail is not coming in or going out. Connect one
          </NavLink>
        )}
        <main id="main" tabIndex={-1} className="scroll-thin min-h-0 flex-1 overflow-y-auto focus-visible:ring-0">{children}</main>
        {!immersive && (
          <nav aria-label="Main" className="corrugated grid grid-cols-5 pb-[env(safe-area-inset-bottom)] lg:hidden">
            {tabs.map((i) => (
              <NavLink key={i.to} to={i.to} end={i.to === "/"} className={({ isActive }) => cn("relative flex h-14 flex-col items-center justify-center gap-1 text-xs font-medium", isActive ? "bg-hull-deep text-hull-ink" : "text-hull-muted")}>
                <i.icon className="size-5" aria-hidden />{i.label}
                {!!(i.badge && badges[i.badge]) && <span className={cn("num absolute left-1/2 top-1 ml-1.5 grid h-4 min-w-4 place-items-center rounded-sm px-1 text-[10px] font-semibold", i.badge === "approvals" ? "bg-flag text-flag-ink" : "bg-hull-ink text-hull")}>{badges[i.badge!] > 99 ? "99+" : badges[i.badge!]}</span>}
              </NavLink>
            ))}
            <button type="button" onClick={() => setMore(true)} className="flex h-14 flex-col items-center justify-center gap-1 text-xs font-medium text-hull-muted"><MenuIcon className="size-5" aria-hidden />More</button>
          </nav>
        )}
      </div>

      <Drawer open={more} onOpenChange={setMore} title="More">
        <div className="corrugated -m-5 flex min-h-full flex-col gap-1 p-4 [&_a]:h-12 [&_a]:text-md">
          <button type="button" onClick={() => { setMore(false); setPalette(true); }} className="mb-2 flex h-12 items-center gap-3 rounded border border-hull-ink/20 px-3 text-hull-ink"><Search className="size-5" aria-hidden />Search or ask</button>
          {[MAIN[4], MAIN[5], ...RECORDS, ...foot].map((i) => <NavItem key={i.to} item={i} onClick={() => setMore(false)} />)}
          <div className="mt-auto pt-6"><AccountMenu /></div>
        </div>
      </Drawer>
      <CommandPalette open={palette} onOpenChange={setPalette} />
      <ShortcutSheet open={sheet} onOpenChange={setSheet} />
    </div>
  );
}
