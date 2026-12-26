/**
 * Pieces that only make sense in freight.
 *
 * The idea they share comes from the check digit painted in a box on every shipping container:
 *   solid box   a person or a rule has verified this
 *   dashed box  AI read this and nobody has checked it yet
 */
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Check, Plane, Ship, TrainFront, Truck } from "lucide-react";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { parseContainer } from "@/lib/container";
import { fmtDate, fmtDateTime, timeLeft } from "@/lib/format";
import { Tooltip } from "./overlay";

export type Trust = "verified" | "unverified" | "doubtful";

export function trustOf(meta?: S["FieldMeta"] | null): Trust {
  if (!meta || meta.verified) return "verified";
  return meta.confidence != null && meta.confidence < 0.6 ? "doubtful" : "unverified";
}

const TRUST_BOX: Record<Trust, string> = {
  verified: "border-solid border-edge/70",
  unverified: "border-dashed border-edge",
  doubtful: "border-dashed border-flag bg-flag-soft",
};
export const TRUST_TEXT: Record<Trust, string> = {
  verified: "Checked",
  unverified: "Read by AI, not checked yet",
  doubtful: "AI is not sure about this. Please check it.",
};

/** A value in its box. Wrap anything AI may have read. */
export function TrustBox({ trust, children, className, onClick, title }: { trust: Trust; children: ReactNode; className?: string; onClick?: () => void; title?: string }) {
  const box = cn("inline-flex min-h-7 max-w-full items-center rounded-sm border px-2 text-left", TRUST_BOX[trust], className);
  const hint = title ?? (trust === "verified" ? undefined : TRUST_TEXT[trust]);
  const body = <><span className="min-w-0 truncate">{children}</span>{trust !== "verified" && <span className="sr-only">({TRUST_TEXT[trust]})</span>}</>;
  return (
    <Tooltip content={hint}>
      {onClick ? <button type="button" onClick={onClick} className={cn(box, "hover:border-action")}>{body}</button> : <span className={box}>{body}</span>}
    </Tooltip>
  );
}

/** A container number the way it is painted: owner, serial, and the check digit in its box. */
export function ContainerNo({ value, className }: { value: string; className?: string }) {
  const parsed = parseContainer(value);
  if (!parsed) return <span className={cn("num font-ref", className)}>{value}</span>;
  return (
    <Tooltip content={parsed.valid ? "Check digit matches" : `Check digit should be ${parsed.expected}. Probably a typo.`}>
      <span className={cn("inline-flex items-center gap-1.5 whitespace-nowrap font-ref num", className)}>
        <span>{parsed.owner} {parsed.serial}</span>
        <span className={cn("grid h-[18px] w-4 place-items-center rounded-[1px] border text-xs font-bold", parsed.valid ? "border-current" : "border-over bg-over-soft text-over")}>{parsed.digit}</span>
        {!parsed.valid && <span className="sr-only">Check digit does not match</span>}
      </span>
    </Tooltip>
  );
}

/** Q-1042, S-2031 and the like. */
export function Ref({ children, to, className }: { children: ReactNode; to?: string; className?: string }) {
  const style = cn("whitespace-nowrap num font-semibold", className);
  return to ? <Link to={to} className={cn(style, "underline decoration-edge/60 underline-offset-[3px] hover:decoration-ink")}>{children}</Link> : <span className={style}>{children}</span>;
}

const MODE_ICON = { sea: Ship, air: Plane, road: Truck, rail: TrainFront };

export function ModeIcon({ mode, className }: { mode?: keyof typeof MODE_ICON | null; className?: string }) {
  if (!mode) return null;
  const Icon = MODE_ICON[mode];
  return <Icon className={cn("size-4 shrink-0 text-muted", className)} aria-label={`${mode} freight`} />;
}

export function Route({ from, to, mode, className }: { from?: string | null; to?: string | null; mode?: keyof typeof MODE_ICON | null; className?: string }) {
  if (!from && !to) return <span className="text-muted">Route not known yet</span>;
  return (
    <span className={cn("inline-flex min-w-0 max-w-full items-center gap-1.5", className)}>
      <ModeIcon mode={mode} className="mr-0.5" />
      <span className="truncate">{from || "?"}</span>
      <ArrowRight className="size-3.5 shrink-0 text-muted" aria-label="to" />
      <span className="truncate">{to || "?"}</span>
    </span>
  );
}

const LEVEL = { over: "text-over", soon: "text-flag-text", ok: "text-muted" };

export function Deadline({ at, className }: { at?: string | null; className?: string }) {
  if (!at) return null;
  const { text, level } = timeLeft(at);
  return <Tooltip content={`Due ${fmtDateTime(at)}`}><span className={cn("num whitespace-nowrap text-sm font-medium", LEVEL[level], className)}>{text}</span></Tooltip>;
}

/**
 * The journey as a line with stops. Compact for table rows; `labels` for detail and tracking pages,
 * where it runs down the page on a phone.
 */
export function MilestoneRail({ milestones, held, labels }: { milestones: S["MilestoneOut"][]; held?: boolean; labels?: boolean }) {
  const last = milestones.reduce((max, m, i) => (m.done_at ? i : max), -1);
  const label = last < 0 ? "Not started" : `${milestones[last].label}, step ${last + 1} of ${milestones.length}`;
  if (!labels)
    return (
      <Tooltip content={held ? `On hold after: ${label}` : label}>
        <span role="img" aria-label={label} className="flex w-full min-w-28 items-center">
          {milestones.map((m, i) => (
            <span key={m.id} className={cn("flex items-center", i > 0 && "flex-1")}>
              {i > 0 && <span className={cn("h-0.5 flex-1", i <= last ? "bg-transit" : "bg-line")} />}
              <span className={cn("size-2.5 rounded-full", i === last ? (held ? "bg-over" : "bg-transit ring-2 ring-transit/25") : m.done_at ? "bg-transit" : "border-[1.5px] border-edge/70 bg-panel")} />
            </span>
          ))}
        </span>
      </Tooltip>
    );
  return (
    <ol className="flex flex-col md:flex-row" aria-label={label}>
      {milestones.map((m, i) => {
        const done = Boolean(m.done_at);
        return (
          <li key={m.id} className="relative flex min-w-0 flex-1 gap-3 pb-5 last:pb-0 md:flex-col md:gap-2 md:pb-0">
            {i < milestones.length - 1 && <span aria-hidden className={cn("absolute left-[9px] top-5 h-full w-0.5 md:left-5 md:top-[9px] md:h-0.5 md:w-full", i < last ? "bg-transit" : "bg-line")} />}
            <span className={cn("relative grid size-5 shrink-0 place-items-center rounded-full border-[1.5px]", done ? "border-transit bg-transit text-panel" : "border-edge/70 bg-panel", i === last && held && "border-over bg-over")}>
              {done && <Check className="size-3.5" strokeWidth={3} aria-hidden />}
            </span>
            <span className="min-w-0 md:pr-3">
              <span className={cn("block text-sm font-medium", !done && "text-muted")}>{m.label}</span>
              <span className="block text-xs text-muted">{done ? fmtDate(m.done_at) : m.planned_on ? `Planned ${fmtDate(m.planned_on)}` : "No date yet"}</span>
              {m.note && <span className="block text-xs text-muted">{m.note}</span>}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
