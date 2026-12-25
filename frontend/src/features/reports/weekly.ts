import type { S } from "@/api/client";
import { fmtDate, toDate } from "@/lib/format";

export type Week = S["WeekPoint"];
export interface Bucket { label: string; long: string; requests: number; quoted: number; won: number }

const quiet = (w: Week) => !w.requests && !w.quoted && !w.won;

/** Drops the empty weeks before the first activity: a long flat line says nothing about how you work. */
export function sinceStart(weekly: Week[]): Week[] {
  const first = weekly.findIndex((w) => !quiet(w));
  return first < 0 ? [] : weekly.slice(first);
}

/** Weeks as they are, or added up by month when there are too many to read. */
export function buckets(weekly: Week[]): Bucket[] {
  if (weekly.length <= 27)
    return weekly.map((w) => ({ label: fmtDate(w.week), long: `Week of ${fmtDate(w.week)}`, requests: w.requests, quoted: w.quoted, won: w.won }));
  const months = new Map<string, Bucket>();
  for (const w of weekly) {
    const date = toDate(w.week);
    const key = `${date.getFullYear()}-${date.getMonth()}`;
    const month = months.get(key) ?? { label: date.toLocaleDateString("en-GB", { month: "short" }), long: date.toLocaleDateString("en-GB", { month: "long", year: "numeric" }), requests: 0, quoted: 0, won: 0 };
    month.requests += w.requests;
    month.quoted += w.quoted;
    month.won += w.won;
    months.set(key, month);
  }
  return [...months.values()];
}

export function downloadCsv(weekly: Week[], days: number) {
  const rows = [["Week starting", "Requests", "Quoted", "Won", "Median hours to quote"], ...weekly.map((w) => [w.week, w.requests, w.quoted, w.won, w.median_quote_hours ?? ""])];
  const url = URL.createObjectURL(new Blob([`\uFEFF${rows.map((r) => r.join(",")).join("\r\n")}\r\n`], { type: "text/csv;charset=utf-8" }));
  const link = Object.assign(document.createElement("a"), { href: url, download: `fortunepro-weekly-${days}-days.csv` });
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
