import type { ReactNode } from "react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { cn } from "@/lib/cn";
import { fmtDate, fmtHours } from "@/lib/format";
import type { Bucket, Week } from "./weekly";

const MUTED = "rgb(var(--muted))";
const RULE = "rgb(var(--line))";
const ACTION = "rgb(var(--action))";
export const PALE = "rgb(var(--action) / 0.45)";
const axis = { tickLine: false, axisLine: false, tick: { fill: MUTED, fontSize: 12 } } as const;

/** One hue, darker as a request gets further. Validated as an ordinal ramp on both surfaces. */
const STEPS = [
  { key: "requests", label: "Requests", fill: PALE },
  { key: "quoted", label: "Quoted", fill: "rgb(var(--action) / 0.7)" },
  { key: "won", label: "Won", fill: ACTION },
] as const;

function Tip({ title, children }: { title: string; children: ReactNode }) {
  return <div className="rounded border border-line bg-panel px-3 py-2 text-sm shadow-pop"><p className="text-muted">{title}</p>{children}</div>;
}

export function SpeedChart({ weekly, summary }: { weekly: Week[]; summary: string }) {
  const last = weekly.reduce((found, w, i) => (w.median_quote_hours != null ? i : found), -1);
  return (
    <figure>
      <figcaption className="mb-2 text-sm text-muted">Median hours from request to quote, by week<span className="sr-only">. {summary}</span></figcaption>
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={weekly} margin={{ top: 18, right: 48, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={RULE} />
            <XAxis dataKey="week" {...axis} tickFormatter={(v: string) => fmtDate(v)} minTickGap={36} tickMargin={8} />
            <YAxis {...axis} width={34} allowDecimals={false} />
            <Tooltip cursor={{ stroke: MUTED, strokeWidth: 1 }} isAnimationActive={false}
              content={({ active, payload }) => {
                const w = active ? (payload?.[0]?.payload as Week | undefined) : undefined;
                return w ? <Tip title={`Week of ${fmtDate(w.week)}`}><p><strong className="num font-semibold">{fmtHours(w.median_quote_hours)}</strong> median, {w.quoted} quoted</p></Tip> : null;
              }} />
            <Line dataKey="median_quote_hours" stroke={ACTION} strokeWidth={2} strokeLinecap="round" connectNulls isAnimationActive={false}
              dot={weekly.length <= 27 ? { r: 3, fill: ACTION, strokeWidth: 0 } : false} activeDot={{ r: 5, stroke: "rgb(var(--panel))", strokeWidth: 2 }}
              label={({ index, x, y, value }: { index?: number; x?: number | string; y?: number | string; value?: unknown }) =>
                index === last ? <text key={index} x={Number(x) + 9} y={Number(y) + 4} fontSize={12} fontWeight={600} fill="rgb(var(--ink))">{fmtHours(Number(value))}</text> : <g key={index} />} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

export function FunnelChart({ data, summary }: { data: Bucket[]; summary: string }) {
  return (
    <figure>
      <figcaption className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
        {STEPS.map((s) => <span key={s.key} className="inline-flex items-center gap-1.5"><span aria-hidden className="size-2.5 rounded-[2px]" style={{ background: s.fill }} />{s.label}</span>)}
        <span className="sr-only">{summary}</span>
      </figcaption>
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 6, right: 0, bottom: 0, left: 0 }} barGap={2} barCategoryGap="22%">
            <CartesianGrid vertical={false} stroke={RULE} />
            <XAxis dataKey="label" {...axis} minTickGap={24} tickMargin={8} />
            <YAxis {...axis} width={34} allowDecimals={false} />
            <Tooltip cursor={{ fill: "rgb(var(--ink) / 0.05)" }} isAnimationActive={false}
              content={({ active, payload }) => {
                const b = active ? (payload?.[0]?.payload as Bucket | undefined) : undefined;
                return b ? (
                  <Tip title={b.long}>
                    {STEPS.map((s) => <p key={s.key} className="flex items-center gap-2"><span aria-hidden className="h-0.5 w-3" style={{ background: s.fill }} /><strong className="num font-semibold">{b[s.key]}</strong><span className="text-muted">{s.label.toLowerCase()}</span></p>)}
                  </Tip>
                ) : null;
              }} />
            {STEPS.map((s) => <Bar key={s.key} dataKey={s.key} fill={s.fill} radius={[3, 3, 0, 0]} maxBarSize={20} isAnimationActive={false} />)}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

/** Names with a bar each, longest first. Plain HTML, so every value can be read without hovering. */
export function RankedBars({ title, rows, className }: { title: string; rows: { name: string; value: number; text: string; note?: string }[]; className?: string }) {
  const max = Math.max(...rows.map((r) => r.value), 0);
  return (
    <div className={cn("min-w-0", className)}>
      <h3 className="mb-2 font-sans text-sm font-medium text-muted">{title}</h3>
      <ul className="space-y-3">
        {rows.map((r) => (
          <li key={r.name}>
            <div className="flex items-baseline justify-between gap-3">
              <span className="min-w-0 truncate" title={r.name}>{r.name}</span>
              <span className="num shrink-0 font-medium">{r.note && <span className="mr-2 text-sm font-normal text-muted">{r.note}</span>}{r.text}</span>
            </div>
            {max > 0 && <div aria-hidden className="mt-1 h-1.5"><div className="h-full min-w-0.5 rounded-r-sm bg-action" style={{ width: `${(Math.max(0, r.value) / max) * 100}%` }} /></div>}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** What was paid to vendors and what was kept, out of what customers paid. The figures sit above it. */
export function MoneySplit({ cost, margin }: { cost: number; margin: number }) {
  if (margin <= 0 || cost <= 0) return null;
  return (
    <div aria-hidden className="mt-4 flex h-7 gap-0.5">
      <div className="rounded" style={{ width: `${(cost / (cost + margin)) * 100}%`, background: PALE }} />
      <div className="flex-1 rounded bg-action" />
    </div>
  );
}
