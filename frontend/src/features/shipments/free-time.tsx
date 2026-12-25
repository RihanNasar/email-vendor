import { useState } from "react";
import { PackageCheck, Pencil } from "lucide-react";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { fmtDate, fmtMoney, plural, toDate } from "@/lib/format";
import { Button, Field, Input, Panel, Popover, Tooltip } from "@/ui";
import type { ShipmentActions } from "./data";
import { addDays, dayGap, todayIso } from "./dates";

type Shipment = S["ShipmentOut"];

/** Free time matters where a box or cargo waits at a terminal: always at sea and on rail, elsewhere once someone sets it. */
export const hasFreeTime = (s: Shipment) => s.free_days != null || s.mode == null || s.mode === "sea" || s.mode === "rail";

const MOST_CELLS = 45;
const DAYS_AHEAD = 5; // how far ahead to show what waiting would cost

/**
 * The clock terminals run on: one cell for each day, filled as it is used up. Past the last free day
 * the cells turn red, and each one costs the daily rate.
 */
export function FreeTimePanel({ shipment, actions, canEdit }: { shipment: Shipment; actions: ShipmentActions; canEdit: boolean }) {
  const clock = shipment.free_time;
  const finished = shipment.status === "cancelled";
  return (
    <Panel title="Free time" actions={canEdit && !finished && <EditTerms shipment={shipment} actions={actions} />}>
      {shipment.free_days == null
        ? <p className="text-muted">Set the free days from the carrier's terms, and the clock starts when the box arrives.</p>
        : clock && shipment.free_time_from
          ? <Clock shipment={shipment} clock={clock} from={shipment.free_time_from} actions={actions} canEdit={canEdit && !finished} />
          : <Forecast shipment={shipment} freeDays={shipment.free_days} />}
    </Panel>
  );
}

function Forecast({ shipment, freeDays }: { shipment: Shipment; freeDays: number }) {
  const rate = shipment.demurrage_per_day;
  return (
    <div>
      <p>
        <span className="font-medium">{plural(freeDays, "free day")}</span>, counted from the day it arrives.
        {shipment.eta && <> With arrival on {fmtDate(shipment.eta)}, the last free day would be <span className="font-medium">{fmtDate(addDays(shipment.eta, freeDays - 1))}</span>.</>}
        {rate ? ` After that it costs ${fmtMoney(rate, shipment.currency)} a day.` : ""}
      </p>
      <Cells currency={shipment.currency} className="mt-3" days={Array.from({ length: Math.min(freeDays, MOST_CELLS) }, (_, i) => ({ kind: "free", day: shipment.eta ? addDays(shipment.eta, i) : null }))} />
    </div>
  );
}

interface Cell { kind: "used" | "free" | "soon" | "over" | "ahead"; day: string | null; now?: boolean; last?: boolean; cost?: string }

function buildCells(from: string, last: string, end: string, stopped: boolean, soon: boolean, rate?: number | null): Cell[] {
  const ahead = rate && soon && !stopped ? DAYS_AHEAD : 0;
  const count = Math.max(dayGap(from, last), dayGap(from, end)) + 1 + ahead;
  return Array.from({ length: Math.max(0, count) }, (_, i) => {
    const day = addDays(from, i);
    const charged = dayGap(last, day);
    const cost = rate && charged > 0 ? Math.round(charged * rate).toLocaleString("en-US", { notation: charged * rate >= 10_000 ? "compact" : "standard" }) : undefined;
    const kind = charged > 0 ? (dayGap(end, day) > 0 ? "ahead" : "over") : dayGap(end, day) <= 0 ? "used" : soon && !stopped ? "soon" : "free";
    return { kind, day, now: !stopped && day === end, last: day === last, cost } as Cell;
  });
}

function Clock({ shipment, clock, from, actions, canEdit }: { shipment: Shipment; clock: S["FreeTime"]; from: string; actions: ShipmentActions; canEdit: boolean }) {
  const { days_left: left, stopped, last_free_day: last, exposure, currency } = clock;
  const rate = shipment.demurrage_per_day;
  const over = left < 0;
  const end = stopped && shipment.free_time_stopped_on ? shipment.free_time_stopped_on : todayIso();
  const cells = buildCells(from, last, end, stopped, left <= 3, rate);
  const headline = over ? `${plural(-left, "day")} over` : stopped ? "Moved in time" : left === 0 ? "Last free day is today" : `${plural(left, "day")} left`;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <div>
          <p className={cn("num font-head text-3xl font-semibold", over ? "text-over" : stopped ? "text-clear" : left <= 3 && "text-flag-text")}>{headline}</p>
          <p className="text-sm text-muted">
            {stopped ? `Moved on ${fmtDate(end)}. The last free day was ${fmtDate(last)}.` : `Last free day ${over ? "was" : "is"} ${fmtDate(last)}. Free time started on ${fmtDate(from)}.`}
          </p>
        </div>
        {over && (
          <div className="sm:text-right">
            {exposure != null
              ? <p className="num font-head text-3xl font-semibold text-over">{fmtMoney(exposure, currency)}</p>
              : <p className="font-medium text-over">Cost not known</p>}
            <p className="num text-sm text-muted">
              {rate ? (stopped ? `at ${fmtMoney(rate, currency)} a day` : `so far, and ${fmtMoney(rate, currency)} more every day`) : "Add the daily rate to see what this costs"}
            </p>
          </div>
        )}
        {!over && !stopped && rate != null && <p className="num text-sm text-muted">Then {fmtMoney(rate, currency)} a day</p>}
      </div>
      <Cells days={cells} currency={currency} />
      {canEdit && (stopped
        ? <Button size="sm" variant="ghost" loading={actions.patch.isPending} onClick={() => actions.patch.mutate({ free_time_stopped_on: null })}>The box has not moved: restart the clock</Button>
        : <MovedButton actions={actions} from={from} urgent={left <= 3} />)}
    </div>
  );
}

const CELL: Record<Cell["kind"], string> = {
  used: "border-transparent bg-ink/20 text-ink",
  free: "border-edge/60 text-muted",
  soon: "border-flag bg-flag text-flag-ink",
  over: "border-over bg-over text-panel",
  ahead: "border-over/50 bg-over-soft text-over",
};
const CELL_TEXT: Record<Cell["kind"], string> = { used: "used", free: "free", soon: "free, running out", over: "charged", ahead: "will be charged" };

function Cells({ days, currency, className }: { days: Cell[]; currency: string; className?: string }) {
  const shown = days.slice(0, MOST_CELLS);
  const count = (kind: Cell["kind"]) => days.filter((d) => d.kind === kind).length;
  const label = `${count("used")} free days used, ${count("free") + count("soon")} left, ${count("over")} charged`;
  return (
    <div className={className} role="img" aria-label={label}>
      <div className="grid gap-1" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(42px, 1fr))" }}>
        {shown.map((cell, i) => (
          <Tooltip key={i} content={cell.day ? `${fmtDate(cell.day)}: ${cell.last ? "last free day, " : ""}${CELL_TEXT[cell.kind]}` : undefined}>
            <span className={cn("num relative flex h-11 flex-col items-center justify-center rounded-sm border text-sm font-medium leading-tight", CELL[cell.kind], cell.now && "ring-2 ring-ink ring-offset-1 ring-offset-panel")}>
              {cell.day ? toDate(cell.day).getDate() : i + 1}
              {cell.cost && <span className="text-[11px] font-normal leading-none">{cell.cost}</span>}
              {cell.last && <span className="absolute inset-y-0 -right-[4px] w-[3px] bg-ink" />}
            </span>
          </Tooltip>
        ))}
      </div>
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
        {days.length > shown.length && <span className="num">and {days.length - shown.length} more days</span>}
        {days.some((d) => d.now) && <span className="inline-flex items-center gap-1.5"><span className="size-2.5 rounded-[1px] ring-2 ring-ink" />Today</span>}
        {days.some((d) => d.last) && <span className="inline-flex items-center gap-1.5"><span className="h-3 w-[3px] bg-ink" />End of free time</span>}
        {days.some((d) => d.cost) && <span>Total cost in {currency} by the end of each day</span>}
      </div>
    </div>
  );
}

function MovedButton({ actions, from, urgent }: { actions: ShipmentActions; from: string; urgent: boolean }) {
  const [open, setOpen] = useState(false);
  const today = todayIso();
  const [day, setDay] = useState(today);
  return (
    <Popover open={open} onOpenChange={setOpen} className="p-4" trigger={<Button variant={urgent ? "flag" : "secondary"} icon={<PackageCheck className="size-4" />}>Box moved</Button>}>
      <div className="space-y-3">
        <Field label="Left the terminal on" hint="This stops the clock."><Input type="date" min={from} max={today} value={day} onChange={(e) => setDay(e.target.value)} /></Field>
        <Button variant="primary" className="w-full" disabled={!day} loading={actions.patch.isPending} onClick={() => actions.patch.mutate({ free_time_stopped_on: day }, { onSuccess: () => setOpen(false) })}>Stop the clock</Button>
      </div>
    </Popover>
  );
}

function EditTerms({ shipment, actions }: { shipment: Shipment; actions: ShipmentActions }) {
  const [open, setOpen] = useState(false);
  return (
    <Popover open={open} onOpenChange={setOpen} align="end" className="p-4" trigger={<Button size="sm" variant="ghost" icon={<Pencil className="size-3.5" />}>{shipment.free_days == null ? "Set free days" : "Change terms"}</Button>}>
      <TermsForm shipment={shipment} actions={actions} onDone={() => setOpen(false)} />
    </Popover>
  );
}

function TermsForm({ shipment, actions, onDone }: { shipment: Shipment; actions: ShipmentActions; onDone: () => void }) {
  const [days, setDays] = useState(shipment.free_days?.toString() ?? "");
  const [from, setFrom] = useState(shipment.free_time_from ?? "");
  const [rate, setRate] = useState(shipment.demurrage_per_day?.toString() ?? "");
  const amount = Number(rate.replace(/,/g, ""));
  return (
    <form className="space-y-4" onSubmit={(e) => {
      e.preventDefault();
      actions.patch.mutate({ free_days: days === "" ? null : Number(days), free_time_from: from || null, demurrage_per_day: rate.trim() === "" ? null : amount }, { onSuccess: onDone });
    }}>
      <Field label="Free days"><Input inputMode="numeric" className="num" value={days} onChange={(e) => setDays(e.target.value.replace(/\D/g, "").slice(0, 3))} placeholder="7" /></Field>
      <Field label="First day counted" hint="Filled in when the arrival is marked."><Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></Field>
      <Field label={`Charge per day after that, in ${shipment.currency}`} error={Number.isFinite(amount) && amount >= 0 ? undefined : "This is not an amount"}>
        <Input inputMode="decimal" className="num" value={rate} onChange={(e) => setRate(e.target.value)} placeholder="150" />
      </Field>
      <Button type="submit" variant="primary" className="w-full" disabled={!Number.isFinite(amount) || amount < 0} loading={actions.patch.isPending}>Save terms</Button>
    </form>
  );
}
