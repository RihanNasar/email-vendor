/** The line under the bar: how things stand, on every page, each word a way to what it counts. */
import { Bell } from "lucide-react";
import { Link } from "react-router-dom";
import type { S } from "@/api/client";
import { countJobs } from "@/features/desk/queue";
import { cn } from "@/lib/cn";
import { fmtAgo, plural } from "@/lib/format";
import { IconButton, Popover } from "@/ui";

const PLACE: Record<string, string> = { quote: "/quotes/", shipment: "/shipments/", thread: "/inbox/", invoice: "/invoices/", partner: "/vendors/", customer: "/customers/" };
export const placeOf = (e: S["EventOut"]) => (PLACE[e.entity_type] ? PLACE[e.entity_type] + e.entity_id : null);
const lateOf = (desk: S["DeskOut"]) => desk.items.filter((i) => i.severity === "over");

export function StatusStrip({ desk, me }: { desk?: S["DeskOut"]; me?: S["MeOut"] }) {
  if (!desk || !me) return <div className="hidden h-10 shrink-0 border-b border-line lg:block" />;
  const late = lateOf(desk).length, last = desk.handled[0], to = last && placeOf(last);
  const words: [string, string, boolean?][] = [
    [late ? `${late} late` : "Nothing late", "/", late > 0], [`${countJobs(desk)} to do`, "/"], [`${desk.pending_approvals} to approve`, "/approvals"],
    [`${desk.shipments_active} on the move`, "/shipments"], [plural(desk.quotes_open, "open quote"), "/quotes"], [`${desk.handled.length} done for you`, "/agents"],
  ];
  return (
    <div className="hidden h-10 shrink-0 items-center gap-6 border-b border-line bg-ground px-6 text-sm text-muted lg:flex xl:px-8">
      <ul className="num flex shrink-0 items-center gap-5">{words.map(([text, link, bad]) => <li key={text}><Link to={link} className={cn("rounded-sm hover:text-ink", bad && "font-medium text-over")}>{text}</Link></li>)}</ul>
      <p className="ml-auto min-w-0 truncate max-xl:hidden">{last && (to ? <Link to={to} className="rounded-sm hover:text-ink">{last.actor_name}: {last.text}, {fmtAgo(last.created_at)}</Link> : `${last.actor_name}: ${last.text}`)}</p>
      <Link to="/settings/mailbox" className="flex shrink-0 items-center gap-2 rounded-sm hover:text-ink max-xl:ml-auto"><span aria-hidden className={cn("size-1.5 rounded-full", me.mailbox_connected ? "bg-clear" : "bg-flag")} />{me.mailbox_connected ? "Mail is connected" : "Connect a mailbox"}</Link>
    </div>
  );
}

/** What is late, and what happened, without leaving the page. */
export function Bells({ desk }: { desk?: S["DeskOut"] }) {
  const late = desk ? lateOf(desk) : [];
  return (
    <Popover align="end" className="w-[380px] p-2" trigger={<span className="relative"><IconButton label={late.length ? `${late.length} late` : "What happened"}><Bell /></IconButton>{late.length > 0 && <span aria-hidden className="pointer-events-none absolute right-1.5 top-1.5 size-2 rounded-full bg-over ring-2 ring-panel" />}</span>}>
      <p className="px-3 pb-1 pt-2 font-medium">{late.length ? "Late" : "Nothing is late"}</p>
      <ul>{late.slice(0, 5).map((i) => <li key={i.key}><Link to={`/?do=${i.key}`} className="block rounded px-3 py-2 hover:bg-sunken"><span className="block truncate">{i.title}</span><span className="block truncate text-sm text-muted">{i.detail}</span></Link></li>)}</ul>
      <p className="mt-1 border-t border-line px-3 pb-1 pt-3 font-medium">Done for you</p>
      <ul>{desk?.handled.slice(0, 4).map((e) => <li key={e.id}><Link to={placeOf(e) ?? "/agents"} className="block rounded px-3 py-2 hover:bg-sunken"><span className="block truncate">{e.text}</span><span className="block text-sm text-muted">{e.actor_name}, {fmtAgo(e.created_at)}</span></Link></li>)}</ul>
      {!desk?.handled.length && <p className="px-3 pb-2 text-muted">Nothing since yesterday.</p>}
    </Popover>
  );
}
