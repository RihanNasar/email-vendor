import type { S } from "@/api/client";
import { daysUntil, fmtDate, fmtHours, fmtPct, plural } from "@/lib/format";
import type { Tone } from "@/ui";

type Card = S["Scorecard"];

/** 1.04 -> "4% above the cheapest" */
export function priceWords(index: number | null | undefined): string | null {
  if (index == null) return null;
  const above = Math.round((index - 1) * 100);
  return above < 1 ? "At the cheapest price" : `${above}% above the cheapest`;
}

export const answerWords = (card: Card): string | null =>
  card.response_rate_pct == null ? null : card.median_response_hours == null ? fmtPct(card.response_rate_pct) : `${fmtPct(card.response_rate_pct)} in ${fmtHours(card.median_response_hours)}`;

/** The sentence behind the score, for people who hover or use a screen reader. */
export function scoreWords(card: Card): string {
  if (card.score == null) return `A score needs 3 answered requests or 3 delivered shipments. So far: ${plural(card.answered, "answer")}, ${plural(card.shipments, "shipment")}.`;
  const parts = [
    card.response_rate_pct != null && `answers ${fmtPct(card.response_rate_pct)} of requests`,
    card.on_time_pct != null && `on time ${fmtPct(card.on_time_pct)}`,
    card.price_index != null && priceWords(card.price_index)!.toLowerCase(),
    card.invoice_accuracy_pct != null && `${fmtPct(card.invoice_accuracy_pct)} of bills right`,
  ].filter(Boolean);
  return `${card.score} out of 100: ${parts.join(", ")}`;
}

export function expiryWords(what: string, on: string | null): { text: string; tone: Tone } | null {
  if (!on) return null;
  const days = daysUntil(on);
  if (days < 0) return { text: `${what} expired ${fmtDate(on)}`, tone: "over" };
  if (days === 0) return { text: `${what} expires today`, tone: "flag" };
  return { text: days <= 30 ? `${what} expires in ${plural(days, "day")}` : `${what} valid to ${fmtDate(on)}`, tone: days <= 30 ? "flag" : "clear" };
}

/** The one thing to say about paperwork in a table cell: the worst of the two dates. */
export function complianceWords(p: Pick<S["PartnerRow"], "compliance" | "license_expires_on" | "insurance_expires_on">): { text: string; tone: Tone } {
  if (p.compliance === "unknown") return { text: "No dates on file", tone: "neutral" };
  if (p.compliance === "ok") return { text: "In date", tone: "clear" };
  const dates = [{ what: "Licence", on: p.license_expires_on }, { what: "Insurance", on: p.insurance_expires_on }].filter((d): d is { what: string; on: string } => Boolean(d.on));
  dates.sort((a, b) => a.on.localeCompare(b.on));
  return (dates[0] && expiryWords(dates[0].what, dates[0].on)) ?? { text: "Check the dates", tone: "flag" };
}

export const laneWords = (lane: S["Lane"]) => `${lane.origin || "Anywhere"} to ${lane.destination || "anywhere"}`;
