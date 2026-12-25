import { Fragment } from "react";
import { Link } from "react-router-dom";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { daysUntil, fmtDate, toDate } from "@/lib/format";
import { progressOf } from "@/map";
import { ModeIcon, Tooltip } from "@/ui";
import { etaDrift } from "./data";
import { addDays, dayGap, todayIso } from "./dates";
import { NextStep, who } from "./row-parts";

type Row = S["ShipmentRow"];
const BACK = 24;
const AHEAD = 28;

/** The days on show: from the first departure to the last date that matters, but never so many that a day disappears. */
export function planWindow(rows: Pick<Row, "etd" | "eta" | "free_time">[], today = todayIso()): { from: string; days: number } {
  const from = rows.map((r) => r.etd).filter((d): d is string => Boolean(d)).reduce((a, b) => (b < a ? b : a), addDays(today, -4));
  const to = rows.flatMap((r) => [r.eta, r.free_time?.last_free_day]).filter((d): d is string => Boolean(d)).reduce((a, b) => (b > a ? b : a), addDays(today, 7));
  const start = Math.max(-BACK, dayGap(today, from)) - 1;
  const end = Math.min(AHEAD, dayGap(today, to)) + 3;
  return { from: addDays(today, start), days: end - start };
}

/** Every shipment against the calendar: when it left, when it lands, how long the container is free after that. */
export function VoyagePlan({ rows, dim }: { rows: Row[]; dim?: boolean }) {
  const { from, days } = planWindow(rows);
  const left = (day: string, end = false) => Math.min(100, Math.max(0, ((dayGap(from, day) + (end ? 1 : 0)) / days) * 100));
  const weeks = Array.from({ length: days }, (_, i) => addDays(from, i)).filter((d) => toDate(d).getDay() === 1);
  const now = ((dayGap(from, todayIso()) + 0.5) / days) * 100;
  const grid = "grid grid-cols-[minmax(0,1fr)] gap-x-6 @2xl:grid-cols-[210px_minmax(0,1fr)] @4xl:grid-cols-[230px_minmax(0,1fr)_200px]";
  return (
    <div className="@container">
      <div className={cn("transition-opacity", dim && "opacity-60")}>
        <div className={cn(grid, "h-9 items-end border-b-2 border-ink pb-1.5 text-sm text-muted")}>
          <span className="hidden @2xl:block" />
          <div className="num relative h-5">
            {weeks.filter((d) => Math.abs(left(d) - now) > 13 && left(d) < 92).map((d) => <span key={d} className="absolute whitespace-nowrap" style={{ left: `${left(d)}%` }}>{fmtDate(d)}</span>)}
            <span className="absolute -translate-x-1/2 font-semibold text-action" style={{ left: `${now}%` }}>Today</span>
          </div>
          <span className="hidden @4xl:block">Next step</span>
        </div>
        <ul className="divide-y divide-line">
          {rows.map((s) => (
            <li key={s.id}>
              <Link to={`/shipments/${s.id}`} className={cn(grid, "items-center py-2.5 hover:bg-sunken focus-visible:ring-inset focus-visible:ring-offset-0")}>
                <span className="min-w-0">
                  <span className="flex items-center gap-2 font-semibold"><ModeIcon mode={s.mode} /><span className="truncate">{s.origin ?? "?"} to {s.destination ?? "?"}</span></span>
                  <span className="block truncate text-sm text-muted"><span className="num">{s.ref}</span>, {who(s)}</span>
                </span>
                <span className="relative block h-11">
                  {weeks.map((d) => <span key={d} aria-hidden className="absolute inset-y-0 w-px bg-line" style={{ left: `${left(d)}%` }} />)}
                  <Bars s={s} left={left} />
                  <span aria-hidden className="absolute -inset-y-2.5 w-0.5 bg-action" style={{ left: `${now}%` }} />
                </span>
                <NextStep shipment={s} className="hidden text-sm @2xl:col-start-2 @2xl:block @4xl:col-start-3" />
              </Link>
            </li>
          ))}
        </ul>
        <ul className="flex flex-wrap gap-x-5 gap-y-1.5 border-t border-line pt-3 text-sm text-muted">
          {([["bg-transit", "Travelled"], ["bg-transit/25", "Still to go"], ["bg-flag", "Free time for the container"], ["bg-over", "On hold or costing money"]] as const).map(([tone, label]) => <li key={label} className="flex items-center gap-2"><span aria-hidden className={cn("h-2.5 w-5 rounded-full", tone)} />{label}</li>)}
        </ul>
      </div>
    </div>
  );
}

function Bars({ s, left }: { s: Row; left: (day: string, end?: boolean) => number }) {
  const landed = s.milestones.find((m) => m.code === "arrived")?.done_at?.slice(0, 10);
  const end = landed ?? s.eta;
  const start = s.milestones.find((m) => m.code === "departed")?.done_at?.slice(0, 10) ?? s.etd ?? end;
  if (!start || !end) return <span className="absolute inset-y-0 left-0 flex items-center text-sm text-muted">No dates yet</span>;
  const held = Boolean(s.exception);
  const progress = progressOf(s) ?? 0;
  const [a, b] = [left(start), Math.max(left(end, true), left(start) + 1.2)];
  const free = s.free_time;
  const edge = Math.max(b, free ? left(free.last_free_day, true) : 0, free && free.days_left < 0 && !free.stopped ? left(todayIso(), true) : 0);
  const drift = etaDrift(s);
  const words = landed ? `Arrived ${fmtDate(landed)}` : daysUntil(end) < 0 ? `Was due ${fmtDate(end)}` : fmtDate(end);
  const bar = "absolute top-1/2 h-3 -translate-y-1/2";
  return (
    <Fragment>
      <Tooltip content={`Leaves ${fmtDate(start)}, arrives ${fmtDate(end)}${drift ? `, first planned for ${fmtDate(drift.planned)}` : ""}${free ? `. Last free day ${fmtDate(free.last_free_day)}` : ""}`}>
        <span className={cn(bar, "overflow-hidden rounded-full", held ? "bg-over/25" : "bg-transit/25")} style={{ left: `${a}%`, width: `${b - a}%` }}>
          <span className={cn("block h-full", held ? "bg-over" : "bg-transit")} style={{ width: `${progress * 100}%` }} />
        </span>
      </Tooltip>
      {free && !free.stopped && left(free.last_free_day, true) > b && <span aria-hidden className={cn(bar, "ml-0.5 rounded-full bg-flag")} style={{ left: `${b}%`, width: `calc(${left(free.last_free_day, true) - b}% - 2px)` }} />}
      {free && !free.stopped && free.days_left < 0 && <span aria-hidden className={cn(bar, "ml-0.5 rounded-full bg-over")} style={{ left: `${left(free.last_free_day, true)}%`, width: `calc(${edge - left(free.last_free_day, true)}% - 2px)` }} />}
      <span className={cn("num absolute top-1/2 -translate-y-1/2 whitespace-nowrap bg-ground/85 px-1 text-sm font-medium", edge > 78 ? "-translate-x-full" : "ml-1", !landed && daysUntil(end) < 0 && "text-over")}
        style={edge > 78 ? { left: `calc(${a}% - 4px)` } : { left: `${edge}%` }}>{words}</span>
    </Fragment>
  );
}
