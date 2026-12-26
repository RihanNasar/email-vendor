import { useEffect, useState, type ReactNode } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  Building2, CheckSquare, CreditCard, FileText, LogOut, MailX, Monitor, Moon, Plus, Receipt, Search, Settings, Ship, Sun, Truck, Users, type LucideIcon,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { NAME } from "@/lib/brand";
import { call, client, session } from "@/api/client";
import { keys, useAction, useMe } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { useShortcuts } from "@/lib/shortcuts";
import { setTheme, useTheme } from "@/lib/theme";
import { Avatar, Drawer, Menu, MenuItem, MenuLabel, MenuSeparator } from "@/ui";
import { countJobs } from "@/features/desk/queue";
import { AGENTS, MAIN, RECORDS, type Badges, type Place } from "./places";
import { BottomNav, TopNav } from "./top-nav";
import { CommandPalette } from "./command-palette";
import { ShortcutSheet } from "./shortcut-sheet";

const APPROVALS: Place = { to: "/approvals", label: "Outgoing mail", icon: CheckSquare };
const SETTINGS: Place = { to: "/settings", label: "Settings", icon: Settings };
const CLIENTS: Place = { to: "/clients", label: "Clients", icon: Users };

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

function useBadges(): Badges {
  const counts = useQuery({ queryKey: [...keys.threads, "counts"], queryFn: () => call(client.GET("/api/v1/threads/counts")), refetchInterval: 30_000 }).data;
  const desk = useQuery({ queryKey: keys.desk, queryFn: () => call(client.GET("/api/v1/desk")), refetchInterval: 60_000 }).data;
  return { today: desk ? countJobs(desk) : 0, inbox: counts?.needs_reply ?? 0 };
}

function DrawerLink({ item, onClick }: { item: Place; onClick: () => void }) {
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
  // A key moves the flag. Without this the word clicked before keeps the focus, and its ring stays behind.
  const go = (to: string) => {
    if (document.activeElement instanceof HTMLElement && document.activeElement.closest('nav[aria-label="Main"]')) document.activeElement.blur();
    navigate(to);
  };
  useShortcuts({
    "?": () => setSheet(true), "/": () => setPalette(true),
    ...Object.fromEntries([...MAIN, ...RECORDS].map((i) => [i.key!, () => go(i.to)])),
  });
  // The server refuses everything else until a temporary password is replaced.
  useEffect(() => {
    if (me?.user.must_change_password && location.pathname !== "/settings/account") navigate("/settings/account", { replace: true });
  }, [me, location.pathname, navigate]);

  // Something opened on a phone needs the whole screen.
  const immersive = /^\/inbox\/\d+/.test(location.pathname) || (location.pathname === "/" && new URLSearchParams(location.search).has("do"));
  const start = START.filter(([, , , needs]) => me?.permissions.includes(needs));
  const admin = me?.platform_admin && !me.support;
  const days = me?.plan.trial_days_left;
  const notice = me?.plan.payment_failed ? "Payment failed" : days === 1 ? "Last day of your trial" : `${days} days left in your trial`;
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
      <header className="hidden h-[72px] shrink-0 items-center gap-5 border-b border-line bg-panel px-6 lg:flex min-[1600px]:gap-7 min-[1440px]:px-8">
        <NavLink to="/" className="inline-flex shrink-0 rounded-sm" aria-label={`${NAME}, go to today`}><Logo /></NavLink>
        <TopNav badges={badges} />
        <div className="flex min-w-0 flex-1 items-center justify-end gap-2">
          {me && !me.plan.ended && (me.plan.payment_failed || (me.plan.trial_days_left != null && me.plan.trial_days_left <= 7)) && (
            <NavLink to="/settings/billing" title={notice} className={cn("relative flex h-9 shrink-0 items-center whitespace-nowrap rounded-full px-2.5 text-sm transition-colors hover:bg-sunken", me.plan.payment_failed ? "text-over" : "text-muted hover:text-ink")}>
              <span aria-hidden className="min-[1760px]:hidden">{me.plan.payment_failed ? <CreditCard className="size-[18px]" /> : days === 1 ? "Last day" : `${days} days left`}</span>
              {me.plan.payment_failed && <span aria-hidden className="absolute left-[23px] top-1.5 size-2 rounded-full bg-over ring-2 ring-panel min-[1760px]:hidden" />}
              <span className="sr-only min-[1760px]:not-sr-only">{notice}</span>
            </NavLink>
          )}
          {me && !me.mailbox_connected && me.has_data && me.permissions.includes("manage") && (
            <NavLink to="/settings/mailbox" title="No mailbox is connected, so mail is not coming in or going out" className="relative flex h-9 shrink-0 items-center gap-2 rounded-full px-2.5 text-sm text-muted transition-colors hover:bg-sunken hover:text-ink"><MailX className="size-[18px]" aria-hidden /><span aria-hidden className="absolute left-[23px] top-1.5 size-2 rounded-full bg-flag ring-2 ring-panel" /><span className="sr-only min-[1760px]:not-sr-only">Connect a mailbox</span></NavLink>
          )}
          {/* Asking and starting are one tool. New is white: the ink on this bar is the flag, and the page has its own main button. */}
          <div className="flex h-11 shrink-0 items-center rounded-full bg-sunken p-1">
            <button type="button" onClick={() => setPalette(true)} aria-label="Search or ask" aria-keyshortcuts="Control+K Meta+K" title={`Search or ask (${mac ? "⌘ K" : "Ctrl K"})`} className="flex h-9 items-center gap-2.5 rounded-full px-2.5 text-left text-muted transition-colors hover:text-ink min-[1440px]:pl-3 min-[1440px]:pr-4 min-[1600px]:w-52 min-[1600px]:pr-2.5">
              <Search className="size-4 shrink-0" aria-hidden />
              <span className="hidden flex-1 whitespace-nowrap min-[1440px]:block">Search or ask</span>
              <span className="hidden text-xs min-[1600px]:block">{mac ? "⌘ K" : "Ctrl K"}</span>
            </button>
            {start.length > 0 && (
              <Menu trigger={<button type="button" className="group flex h-9 shrink-0 items-center gap-1.5 rounded-full bg-panel pl-3 pr-4 font-medium dark:bg-line text-ink shadow-[0_1px_2px_rgb(var(--shadow)/0.18)] transition-shadow hover:shadow-[0_3px_10px_-2px_rgb(var(--shadow)/0.35)]"><Plus className="size-4 transition-transform duration-200 group-data-[state=open]:rotate-45" aria-hidden />New</button>}>
                {start.map(([label, to, Icon]) => <MenuItem key={to} icon={<Icon />} onSelect={() => navigate(to)}>{label}</MenuItem>)}
              </Menu>
            )}
          </div>
          <AccountMenu />
        </div>
      </header>
      <main id="main" tabIndex={-1} className="scroll-thin min-h-0 flex-1 overflow-y-auto focus-visible:ring-0">{children}</main>
      {!immersive && <BottomNav badges={badges} onMore={() => setMore(true)} />}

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
