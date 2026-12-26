import { Link, useNavigate } from "react-router-dom";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { SHIPMENT_STATUS } from "@/lib/labels";
import { ModeIcon, Ref, Route } from "@/ui";
import { Eta, FreeTimeNote, groupByDue, NextStep, who } from "./row-parts";

type Row = S["ShipmentRow"];

export function GroupTitle({ label, count, tone }: { label: string; count: number; tone?: string }) {
  return <span className="flex items-baseline gap-2"><span className={cn("font-head text-lg", tone)}>{label}</span><span className="num text-sm text-muted">{count}</span></span>;
}

/** Where it goes, when it lands, what to do. One row for every size of screen. */
export function ShipmentList({ rows, dim }: { rows: Row[]; dim?: boolean }) {
  return (
    <div className={cn("space-y-6 transition-opacity", dim && "opacity-60")}>
      {groupByDue(rows).map((group) => (
        <section key={group.key} aria-label={group.label} className="card">
          <h2 className={cn("border-b border-line pb-3 pt-3 text-base tracking-normal", group.tone ?? "text-muted")}>{group.label}</h2>
          <ul className="divide-y divide-line">
            {group.rows.map((s) => (
              <li key={s.id}>
                <Link to={`/shipments/${s.id}`} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-6 gap-y-2 rounded-sm py-5 transition-colors hover:bg-ground md:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_130px]">
                  <span className="min-w-0">
                    <Route from={s.origin} to={s.destination} className="text-md font-medium" />
                    <span className="block truncate text-sm text-muted">{who(s)}, {s.ref}</span>
                  </span>
                  <NextStep shipment={s} className="min-w-0 max-md:order-last max-md:col-span-2" />
                  <Eta shipment={s} className="text-right" />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

const LANES: S["ShipmentBrief"]["status"][] = ["planned", "booked", "in_transit", "arrived", "customs", "delivered"];

/** The same shipments by where they are. Moving a card would hide which step was done, so steps are marked on the shipment. */
export function ShipmentBoard({ rows, showDelivered }: { rows: Row[]; showDelivered: boolean }) {
  const lanes = LANES.filter((status) => status !== "delivered" || showDelivered);
  return (
    <div className="scroll-thin -mx-4 overflow-x-auto px-4 pb-2 md:-mx-8 md:px-8" tabIndex={0} role="region" aria-label="Shipments by status">
      <div className="grid grid-flow-col gap-3" style={{ gridAutoColumns: "minmax(184px, 1fr)" }}>
        {lanes.map((status) => {
          const cards = rows.filter((r) => r.status === status);
          return (
            <section key={status} className="flex flex-col rounded-md bg-sunken" aria-label={SHIPMENT_STATUS[status].label}>
              <h2 className="px-4 pb-1 pt-3"><GroupTitle label={SHIPMENT_STATUS[status].label} count={cards.length} /></h2>
              <ul className="space-y-2 p-2">
                {cards.map((s) => <li key={s.id}><Tile shipment={s} /></li>)}
                {!cards.length && <li className="px-1 py-6 text-center text-sm text-muted">None</li>}
              </ul>
            </section>
          );
        })}
      </div>
    </div>
  );
}

function Tile({ shipment: s }: { shipment: Row }) {
  const navigate = useNavigate();
  return (
    <div className="cursor-pointer rounded border border-line bg-panel p-3.5 hover:border-edge" onClick={(e) => { if (!(e.target as HTMLElement).closest("a,button")) navigate(`/shipments/${s.id}`); }}>
      <div className="flex items-center gap-2"><Ref to={`/shipments/${s.id}`}>{s.ref}</Ref><ModeIcon mode={s.mode} className="ml-auto" /></div>
      <Route from={s.origin} to={s.destination} className="mt-0.5 font-medium" />
      <p className="truncate text-xs text-muted">{who(s)}</p>
      {s.next_step !== "All done" && <NextStep shipment={s} className="mt-2 border-t border-line pt-2 text-sm" />}
      {!s.free_time?.stopped && <FreeTimeNote value={s.free_time} className="mt-1 block" />}
    </div>
  );
}
