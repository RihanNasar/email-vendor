/** The facts about a shipment that its table row, card and board tile all show. */
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { daysUntil, fmtDate, fmtMoney, plural } from "@/lib/format";
import { Tooltip } from "@/ui";
import { etaDrift } from "./data";

type Row = S["ShipmentRow"];

export function freeTimeText(f: S["FreeTime"]): { text: string; tone: string } {
  if (f.days_left < 0) {
    const cost = f.exposure ? `, ${fmtMoney(f.exposure, f.currency)}` : "";
    return { text: `${plural(-f.days_left, "day")} over${cost}`, tone: f.stopped ? "text-muted" : "text-over" };
  }
  if (f.stopped) return { text: "Moved in time", tone: "text-muted" };
  if (f.days_left === 0) return { text: "Last free day", tone: "text-flag-text" };
  return { text: `${plural(f.days_left, "day")} left`, tone: f.days_left <= 3 ? "text-flag-text" : "text-muted" };
}

export function FreeTimeNote({ value, className }: { value: Row["free_time"]; className?: string }) {
  if (!value) return null;
  const { text, tone } = freeTimeText(value);
  return (
    <Tooltip content={`Last free day: ${fmtDate(value.last_free_day)}`}>
      <span className={cn("num text-sm font-medium", tone, className)}>{text}</span>
    </Tooltip>
  );
}

export function Eta({ shipment, className }: { shipment: Row; className?: string }) {
  const arrived = shipment.milestones.find((m) => m.code === "arrived")?.done_at;
  const drift = etaDrift(shipment);
  const day = arrived ?? shipment.eta;
  if (!day) return <span className={cn("text-muted", className)}>No ETA</span>;
  const missed = !arrived && !["delivered", "cancelled"].includes(shipment.status) && daysUntil(day) < 0;
  return (
    <span className={cn("block leading-tight", className)}>
      <span className="num whitespace-nowrap">{arrived ? `Arrived ${fmtDate(day)}` : fmtDate(day)}</span>
      {missed ? <span className="block whitespace-nowrap text-xs text-over">Date has passed</span>
        : drift && (
          <Tooltip content={`First planned for ${fmtDate(drift.planned)}`}>
            <span className={cn("block whitespace-nowrap text-xs", drift.days > 0 ? "text-over" : "text-clear")}>
              {plural(Math.abs(drift.days), "day")} {drift.days > 0 ? "late" : "early"}
            </span>
          </Tooltip>
        )}
    </span>
  );
}

export function NextStep({ shipment, className }: { shipment: Row; className?: string }) {
  const on = shipment.next_step_on;
  const late = on != null && daysUntil(on) < 0;
  return (
    <span className={cn("block leading-tight", className)}>
      <span className={cn("line-clamp-2", shipment.exception && "text-over")}>{shipment.next_step}</span>
      {on && <span className={cn("num block text-xs", late ? "text-over" : "text-muted")}>{dueWords(on)}</span>}
    </span>
  );
}

export function dueWords(day: string): string {
  const days = daysUntil(day);
  if (days === 0) return "Today";
  if (days === 1) return "Tomorrow";
  if (days < 0) return `${plural(-days, "day")} late`;
  return days < 7 ? `In ${days} days` : fmtDate(day);
}

export function Docs({ shipment }: { shipment: Row }) {
  if (!shipment.docs_required) return null;
  if (!shipment.docs_missing) return <span className="text-sm text-muted">Complete</span>;
  return <span className="num whitespace-nowrap text-sm font-medium text-flag-text">{shipment.docs_missing} missing</span>;
}

export const who = (s: Row) => s.customer?.name ?? s.contact_name ?? "No customer";

export interface Group { key: string; label: string; tone?: string; rows: Row[] }

/** Rows by when their next step is due. The server already sorted them. */
export function groupByDue(rows: Row[]): Group[] {
  const groups: Group[] = [
    { key: "overdue", label: "Overdue", tone: "text-over", rows: [] },
    { key: "today", label: "Today", rows: [] },
    { key: "week", label: "This week", rows: [] },
    { key: "later", label: "Later", rows: [] },
    { key: "none", label: "No date", rows: [] },
    { key: "closed", label: "Finished", rows: [] },
  ];
  for (const row of rows) {
    const days = row.next_step_on ? daysUntil(row.next_step_on) : null;
    const index = ["delivered", "cancelled"].includes(row.status) ? 5 : days == null ? 4 : days < 0 ? 0 : days === 0 ? 1 : days < 7 ? 2 : 3;
    groups[index].rows.push(row);
  }
  return groups.filter((g) => g.rows.length);
}
