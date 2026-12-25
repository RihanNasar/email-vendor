import { useNavigate } from "react-router-dom";
import { AlertOctagon } from "lucide-react";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { plural } from "@/lib/format";
import { SHIPMENT_STATUS } from "@/lib/labels";
import { MilestoneRail, ModeIcon, Ref, Route, Tag } from "@/ui";
import { Eta, FreeTimeNote, groupByDue, NextStep, who } from "./row-parts";

type Row = S["ShipmentRow"];

export function GroupTitle({ label, count, tone }: { label: string; count: number; tone?: string }) {
  return <span className="flex items-baseline gap-2"><span className={cn("font-head text-lg font-semibold", tone)}>{label}</span><span className="num text-sm text-muted">{count}</span></span>;
}

/** From lg up. Below that the same rows are a list, because eight columns do not fit. */
export function ShipmentTable({ rows, dim }: { rows: Row[]; dim?: boolean }) {
  const navigate = useNavigate();
  return (
    <div className={cn("overflow-hidden rounded border border-line bg-panel transition-opacity", dim && "opacity-60")}>
      <table className="data-table table-fixed [&_tr[data-link]>td]:py-2.5">
        <colgroup>
          <col className="w-[17%]" /><col className="w-[18%]" /><col className="w-[15%]" /><col className="w-[10%]" />
          <col className="w-[17%]" /><col className="w-[9%]" /><col className="hidden w-[13%] xl:table-column" />
        </colgroup>
        <thead>
          <tr className="bg-sunken">
            <th>Shipment</th><th>Route</th><th>Progress</th><th>Arrival</th><th>Next step</th><th>Free time</th><th className="hidden xl:table-cell">Vendor</th>
          </tr>
        </thead>
        {groupByDue(rows).map((group) => (
          <tbody key={group.key} aria-label={group.label}>
            <tr>
              <th colSpan={6} scope="rowgroup" className="!h-auto !pb-1.5 !pt-4 !text-ink"><GroupTitle label={group.label} tone={group.tone} count={group.rows.length} /></th>
              <td className="hidden xl:table-cell" />
            </tr>
            {group.rows.map((s) => (
              <tr key={s.id} data-link onClick={(e) => { if (!(e.target as HTMLElement).closest("a,button")) navigate(`/shipments/${s.id}`); }}>
                <td>
                  <Ref to={`/shipments/${s.id}`}>{s.ref}</Ref>
                  <span className="block truncate" title={who(s)}>{who(s)}</span>
                </td>
                <td>
                  <Route from={s.origin} to={s.destination} mode={s.mode} className="font-medium" />
                  {s.commodity && <span className="block truncate text-xs text-muted">{s.commodity}</span>}
                </td>
                <td>
                  <span className="flex items-center gap-1.5 text-xs text-muted">
                    {s.exception ? <span className="inline-flex items-center gap-1 font-medium text-over"><AlertOctagon className="size-3.5" aria-hidden />On hold</span> : SHIPMENT_STATUS[s.status].label}
                  </span>
                  <span className="mt-1.5 block pr-3"><MilestoneRail milestones={s.milestones} held={Boolean(s.exception)} /></span>
                </td>
                <td><Eta shipment={s} /></td>
                <td><NextStep shipment={s} />{s.docs_missing > 0 && !/^Get /.test(s.next_step) && <span className="num block text-xs font-medium text-flag-text">{plural(s.docs_missing, "document")} missing</span>}</td>
                <td><FreeTimeNote value={s.free_time} /></td>
                <td className="hidden xl:table-cell"><span className="block truncate" title={s.partner?.company}>{s.partner?.company ?? <span className="text-muted">None yet</span>}</span></td>
              </tr>
            ))}
          </tbody>
        ))}
      </table>
    </div>
  );
}

export function ShipmentCards({ rows, dim }: { rows: Row[]; dim?: boolean }) {
  return (
    <div className={cn("space-y-5 transition-opacity", dim && "opacity-60")}>
      {groupByDue(rows).map((group) => (
        <section key={group.key} aria-label={group.label}>
          <h2 className="mb-1.5 px-1"><GroupTitle label={group.label} tone={group.tone} count={group.rows.length} /></h2>
          <ul className="divide-y divide-line rounded border border-line bg-panel">
            {group.rows.map((s) => <li key={s.id}><ShipmentCard shipment={s} /></li>)}
          </ul>
        </section>
      ))}
    </div>
  );
}

function ShipmentCard({ shipment: s }: { shipment: Row }) {
  const navigate = useNavigate();
  return (
    <div className="cursor-pointer p-3.5 active:bg-sunken" onClick={(e) => { if (!(e.target as HTMLElement).closest("a,button")) navigate(`/shipments/${s.id}`); }}>
      <div className="flex items-center gap-2">
        <Ref to={`/shipments/${s.id}`} className="py-1">{s.ref}</Ref>
        <span className="min-w-0 flex-1 truncate text-sm text-muted">{who(s)}</span>
        {s.exception ? <Tag tone="over" icon={<AlertOctagon />}>On hold</Tag> : <Tag tone={SHIPMENT_STATUS[s.status].tone}>{SHIPMENT_STATUS[s.status].label}</Tag>}
      </div>
      <Route from={s.origin} to={s.destination} mode={s.mode} className="mt-1 text-md font-medium" />
      <div className="my-3"><MilestoneRail milestones={s.milestones} held={Boolean(s.exception)} /></div>
      <div className="flex items-start justify-between gap-4">
        <NextStep shipment={s} className="min-w-0 flex-1" />
        <Eta shipment={s} className="shrink-0 text-right text-sm" />
      </div>
      {(s.free_time || (s.docs_missing > 0 && !/^Get /.test(s.next_step))) && (
        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
          <FreeTimeNote value={s.free_time} />
          {s.docs_missing > 0 && !/^Get /.test(s.next_step) && <span className="num text-sm font-medium text-flag-text">{plural(s.docs_missing, "document")} missing</span>}
        </div>
      )}
    </div>
  );
}

const LANES: S["ShipmentBrief"]["status"][] = ["planned", "booked", "in_transit", "arrived", "customs", "delivered"];

/** The same shipments by where they are. Moving a card would hide which step was done, so steps are marked on the shipment. */
export function ShipmentBoard({ rows, showDelivered }: { rows: Row[]; showDelivered: boolean }) {
  const lanes = LANES.filter((status) => status !== "delivered" || showDelivered);
  return (
    <div className="scroll-thin -mx-4 overflow-x-auto px-4 pb-2 md:-mx-6 md:px-6" tabIndex={0} role="region" aria-label="Shipments by status">
      <div className="grid min-w-max grid-flow-col gap-3 xl:min-w-0" style={{ gridAutoColumns: "minmax(216px, 1fr)" }}>
        {lanes.map((status) => {
          const cards = rows.filter((r) => r.status === status);
          return (
            <section key={status} className="flex flex-col rounded border border-line bg-sunken" aria-label={SHIPMENT_STATUS[status].label}>
              <h2 className="border-b border-line px-3 py-2"><GroupTitle label={SHIPMENT_STATUS[status].label} count={cards.length} /></h2>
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
    <div className="cursor-pointer rounded border border-line bg-panel p-2.5 hover:border-edge" onClick={(e) => { if (!(e.target as HTMLElement).closest("a,button")) navigate(`/shipments/${s.id}`); }}>
      <div className="flex items-center gap-2"><Ref to={`/shipments/${s.id}`}>{s.ref}</Ref><ModeIcon mode={s.mode} className="ml-auto" /></div>
      <Route from={s.origin} to={s.destination} className="mt-0.5 font-medium" />
      <p className="truncate text-xs text-muted">{who(s)}</p>
      {s.next_step !== "All done" && <NextStep shipment={s} className="mt-2 border-t border-line pt-2 text-sm" />}
      {!s.free_time?.stopped && <FreeTimeNote value={s.free_time} className="mt-1 block" />}
    </div>
  );
}
