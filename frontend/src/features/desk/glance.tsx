/** What stands beside the day's list: where the cargo is, how things stand, what the agents did meanwhile. */
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import type { S } from "@/api/client";
import { useShipments } from "@/features/shipments/data";
import { fmtAgo } from "@/lib/format";
import { RouteMap, shipmentLane, type Lane } from "@/map";

const Card = ({ title, to, more, children }: { title: string; to?: string; more?: string; children: ReactNode }) => (
  <section className="relief overflow-hidden">
    <header className="flex items-baseline justify-between gap-3 px-6 pb-3 pt-5"><h2 className="text-lg">{title}</h2>{to && <Link to={to} className="rounded-sm text-sm text-muted hover:text-ink">{more}</Link>}</header>
    {children}
  </section>
);
const EXAMPLE: Lane[] = [{ key: 1, from: "Shanghai", to: "Jeddah", mode: "sea", progress: 0.6, strong: true }, { key: 2, from: "Mumbai", to: "Jebel Ali", mode: "sea", progress: 0.35 }, { key: 3, from: "Rotterdam", to: "Jeddah", mode: "sea", progress: 0.5 }];
const PLACE: Record<string, string> = { quote: "/quotes/", shipment: "/shipments/", thread: "/inbox/", invoice: "/invoices/", partner: "/vendors/", customer: "/customers/" };

export function Glance({ desk, mail }: { desk: S["DeskOut"]; mail?: ReactNode }) {
  const moving = useShipments({ view: "active", limit: 100 });
  const lanes = (moving.data?.items ?? []).map((s) => shipmentLane(s));
  const hours = desk.median_quote_hours_30d;
  const numbers: [string, string | number, string][] = [
    ["Active shipments", desk.shipments_active, "/shipments"], ["Open quotes", desk.quotes_open, "/quotes"],
    ["Mail to approve", desk.pending_approvals, "/approvals"], ["Usual time to quote", hours == null ? "–" : `${hours < 10 ? Math.round(hours * 10) / 10 : Math.round(hours)} h`, "/reports"],
  ];
  return (
    <aside aria-label="How things stand" className="grid content-start gap-5 max-xl:md:grid-cols-2 xl:gap-6">
      <Card title={lanes.length || moving.isPending ? "On the move" : "Your cargo will show here"} to={lanes.length ? "/shipments?layout=map" : undefined} more="Open the map">
        <RouteMap lanes={lanes.length ? lanes : moving.isPending ? [] : EXAMPLE} className="h-[210px]" inset={{ top: 34, bottom: 34, left: 40, right: 50 }} label={lanes.length ? "Map of your active shipments" : "An example map"} />
        <p className="px-6 py-3 text-sm text-muted">{lanes.length ? "Positions are worked out from the dates." : "These three lanes are an example."}</p>
      </Card>
      <Card title="How it stands">
        <dl className="grid grid-cols-2 border-t border-line">
          {numbers.map(([label, value, to], i) => (
            <Link key={label} to={to} className={`flex flex-col-reverse justify-end px-6 py-4 transition-colors hover:bg-sunken/60 ${i % 2 ? "border-l border-line" : ""} ${i > 1 ? "border-t border-line" : ""}`}>
              <dt className="text-sm text-muted">{label}</dt><dd className="num font-head text-2xl">{value}</dd>
            </Link>
          ))}
        </dl>
      </Card>
      <Card title="Done for you since yesterday" to="/agents" more="All agents">
        {desk.handled.length ? (
          <ul className="border-t border-line px-3 py-2">
            {desk.handled.slice(0, 5).map((e) => {
              const to = PLACE[e.entity_type], body = <><span className="line-clamp-2">{e.text}</span><span className="text-sm text-muted">{e.actor_name}, {fmtAgo(e.created_at)}</span></>;
              return <li key={e.id}>{to ? <Link to={to + e.entity_id} className="block rounded px-3 py-2.5 transition-colors hover:bg-sunken/60">{body}</Link> : <div className="px-3 py-2.5">{body}</div>}</li>;
            })}
          </ul>
        ) : <p className="border-t border-line px-6 py-4 text-muted">Nothing yet. Sixteen agents are ready, and none sends anything before you say so.</p>}
      </Card>
      {mail}
    </aside>
  );
}
