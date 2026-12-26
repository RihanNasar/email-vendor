import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { fmtDate, fmtMoney, plural } from "@/lib/format";
import { Tooltip } from "@/ui";
import { lanePosition } from "./money";

/** Where one offer sits between the cheapest and dearest price seen on this lane. The tick is the usual price. */
export function LaneMark({ total, lane, base, className }: { total: number | null; lane: S["LaneStats"]; base: string; className?: string }) {
  const at = lanePosition(total, lane);
  if (!at) return <span className="text-muted">No history</span>;
  const usual = lanePosition(lane.median ?? null, lane)!.pct;
  return (
    <Tooltip content={`Past offers here: ${fmtMoney(lane.low, base)} to ${fmtMoney(lane.high, base)}, usually ${fmtMoney(lane.median, base)}`}>
      <span className={cn("block", className)}>
        <span aria-hidden className="relative mx-[5px] block h-4">
          <span className="absolute inset-x-0 top-1/2 h-1 -translate-y-1/2 rounded-full bg-ink/15" />
          <span className="absolute top-1/2 h-3 w-0.5 -translate-x-1/2 -translate-y-1/2 bg-edge" style={{ left: `${usual}%` }} />
          <span className="absolute top-1/2 size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-action ring-2 ring-panel" style={{ left: `${at.pct}%` }} />
        </span>
        <span className="block text-xs text-muted">{at.note}</span>
      </span>
    </Tooltip>
  );
}

export function LaneSummary({ lane, base }: { lane: S["LaneStats"]; base: string }) {
  if (!lane.sample || lane.median == null) return <>No earlier offers on this lane to compare with.</>;
  return (
    <>
      This lane before: usually <strong className="num font-semibold text-ink">{fmtMoney(lane.median, base)}</strong>
      {lane.low != null && lane.high != null && lane.high > lane.low && <span className="num">, from {fmtMoney(lane.low, base)} to {fmtMoney(lane.high, base)}</span>} ({plural(lane.sample, "offer")}).
      {lane.last_total != null && <span className="num"> Last: {fmtMoney(lane.last_total, base)}{lane.last_partner ? ` from ${lane.last_partner}` : ""}{lane.last_at ? `, ${fmtDate(lane.last_at)}` : ""}.</span>}
    </>
  );
}
