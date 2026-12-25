/** Pricing maths. Pure, so the numbers a customer is charged are tested without a screen. */
import type { S } from "@/api/client";

type Line = S["ChargeLine"];
export type Rates = Record<string, number>;
export interface Markup { type: "percent" | "fixed"; value: number }

export const round2 = (n: number) => Math.round((n + Math.sign(n) * Number.EPSILON) * 100) / 100;
export const sumLines = (lines: Line[]) => round2(lines.reduce((sum, l) => sum + (Number.isFinite(l.amount) ? l.amount : 0), 0));

/** `rates` says how many units of base one unit is worth. null when a rate is missing: never guess, never 0. */
export function convert(amount: number, from: string, to: string, rates: Rates, base: string): number | null {
  if (from === to) return amount;
  const worth = (code: string) => (code === base ? 1 : rates[code]);
  const a = worth(from), b = worth(to);
  return a && b ? round2((amount * a) / b) : null;
}

/** The currencies that stop a conversion, to name them in the message. */
export const missingRates = (codes: string[], rates: Rates, base: string) =>
  [...new Set(codes)].filter((c) => c !== base && !rates[c]);

export const applyMarkup = (cost: number, markup: Markup) =>
  round2(markup.type === "percent" ? cost * (1 + markup.value / 100) : cost + markup.value);

/**
 * The vendor's charges at our price. A fixed amount is spread over the charges in proportion, so no line shows
 * the customer what we add. Rounding differences go on the largest line: the lines always add up to the total.
 */
export function buildSellLines(costLines: Line[], cost: number, markup: Markup): Line[] {
  const lines = costLines.map((l) => ({ label: l.label, amount: l.amount }));
  if (!lines.length) return [];
  const original = sumLines(lines);
  const target = applyMarkup(cost, markup);
  const largest = lines.reduce((best, l, i) => (l.amount > lines[best].amount ? i : best), 0);
  if (!original) {
    lines[largest].amount = target;
    return lines;
  }
  const scaled = lines.map((l) => ({ ...l, amount: round2((l.amount * target) / original) }));
  scaled[largest].amount = round2(scaled[largest].amount + target - sumLines(scaled));
  return scaled;
}

export interface Margin {
  amount: number;
  /** Share of the selling price we keep. */
  marginPct: number | null;
  /** What was added on top of cost. */
  markupPct: number | null;
  level: "loss" | "thin" | "ok";
}

export const THIN_MARGIN_PCT = 5;

/** Both amounts in the same currency. null when either is unknown. */
export function marginOf(sell?: number | null, cost?: number | null): Margin | null {
  if (sell == null || cost == null) return null;
  const amount = round2(sell - cost);
  const marginPct = sell > 0 ? (amount / sell) * 100 : null;
  return {
    amount,
    marginPct,
    markupPct: cost > 0 ? (amount / cost) * 100 : null,
    level: amount < 0 ? "loss" : marginPct == null || marginPct < THIN_MARGIN_PCT ? "thin" : "ok",
  };
}

/** One decimal only when it says something: 14%, 4.6%. */
export function fmtRate(pct?: number | null): string {
  if (pct == null) return "";
  const rounded = Math.abs(pct) < 10 ? Math.round(pct * 10) / 10 : Math.round(pct);
  return `${Object.is(rounded, -0) ? 0 : rounded}%`;
}

/** Vendors name the same charge differently. Only well-known synonyms are merged; anything else keeps its own row. */
const SYNONYMS: [RegExp, string][] = [
  [/^((ocean|sea) ?freight( charges?)?|seefracht)$/, "ocean freight"],
  [/^air ?freight( charges?)?$/, "air freight"],
  [/^(othc|origin (thc|terminal handling( charges?)?)|thc origin)$/, "origin terminal handling"],
  [/^(dthc|destination (thc|terminal handling( charges?)?)|thc destination)$/, "destination terminal handling"],
  [/^(thc|terminal handling( charges?)?)$/, "terminal handling"],
  [/^(doc(s|umentation)?|documents?)( fees?| charges?)?$/, "documentation"],
  [/^(customs )?clearance( fees?| charges?)?$|^customs$/, "customs clearance"],
  [/^(d\/?o|delivery order)( fees?| charges?)?$/, "delivery order"],
];

export function chargeKey(label: string): string {
  const text = label.toLowerCase().replace(/[().,:]/g, " ").replace(/&/g, " and ").replace(/\s+/g, " ").trim();
  const known = (t: string) => SYNONYMS.find(([pattern]) => pattern.test(t))?.[1];
  // "Seefracht / Ocean freight": the same charge in two languages.
  return known(text) ?? text.split(" / ").map(known).find(Boolean) ?? text;
}

export interface ChargeRow {
  key: string;
  label: string;
  /** By offer id. A charge the vendor did not mention is absent, which is not the same as 0. */
  amounts: Map<number, number>;
}

/** Offers side by side: a row per charge, the ones most vendors quote first. */
export function chargeRows(offers: { id: number; lines: Line[] }[]): ChargeRow[] {
  const rows = new Map<string, ChargeRow>();
  for (const offer of offers)
    for (const line of offer.lines) {
      const key = chargeKey(line.label);
      const row = rows.get(key) ?? { key, label: line.label, amounts: new Map<number, number>() };
      row.amounts.set(offer.id, round2((row.amounts.get(offer.id) ?? 0) + line.amount));
      rows.set(key, row);
    }
  return [...rows.values()].sort((a, b) => b.amounts.size - a.amounts.size);
}

export interface LanePosition { pct: number; note: string }

/** Where an offer sits between the lowest and highest price seen on this lane. null without enough history. */
export function lanePosition(total: number | null, lane: S["LaneStats"]): LanePosition | null {
  const { low, median, high, sample } = lane;
  if (total == null || low == null || median == null || high == null || sample < 2) return null;
  const pct = high > low ? Math.min(100, Math.max(0, ((total - low) / (high - low)) * 100)) : 50;
  const diff = median > 0 ? ((total - median) / median) * 100 : 0;
  if (Math.abs(diff) < 3) return { pct, note: "About usual" };
  return { pct, note: `${fmtRate(Math.abs(diff))} ${diff < 0 ? "under" : "over"} usual` };
}
