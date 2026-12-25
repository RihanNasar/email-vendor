/** What should happen next on a quote, in one sentence. The list and the workspace say the same thing. */
import type { S } from "@/api/client";
import { daysUntil, fmtAgo, fmtDate, fmtMoney, plural, toDate } from "@/lib/format";
import { CARGO_FIELD } from "@/lib/labels";

export type Section = "request" | "vendors" | "offers" | "price" | "outcome";

export interface NextStep {
  text: string;
  /** act: ours to do. wait: someone else's. done: nothing left. */
  kind: "act" | "wait" | "done";
  section: Section;
  /** What the button that takes you there says. */
  action: string;
  /** Where the button leads, when that is not a part of the quote. */
  to?: string;
}

type Known = S["QuoteRow"] & Partial<Pick<S["QuoteOut"], "field_meta" | "offers" | "rate_requests" | "viewed_at" | "shipment_id">>;

const QUESTION: Record<string, string> = {
  origin: "origin", destination: "destination", mode: "mode", equipment: "equipment", commodity: "goods", packages: "packages",
  weight_kg: "weight", volume_cbm: "volume", ready_on: "ready date", incoterm: "incoterm", hs_code: "HS code", cargo_value: "cargo value",
  cargo_currency: "value currency", contact_email: "customer email", items: "items", delivery_address: "delivery address",
};
export const fieldWord = (name: string) => QUESTION[name] ?? (CARGO_FIELD[name] ?? name.replace(/_/g, " ")).toLowerCase();

export function listWords(words: string[], max = 3): string {
  const shown = words.length > max ? [...words.slice(0, max - 1), `${words.length - max + 1} more`] : words;
  return shown.length < 2 ? (shown[0] ?? "") : `${shown.slice(0, -1).join(", ")} and ${shown[shown.length - 1]}`;
}

export const uncheckedFields = (quote: Pick<S["QuoteOut"], "field_meta">) =>
  Object.entries(quote.field_meta).filter(([, meta]) => !meta.verified).map(([name]) => name);

export function nextStep(quote: Known, now = Date.now()): NextStep {
  if (quote.stage === "won")
    return { kind: "done", section: "outcome", text: quote.shipment_id ? "Won. The shipment has been created." : "Won", action: "Open the shipment" };
  if (quote.stage === "lost") return { kind: "done", section: "outcome", text: "Lost", action: "See why" };

  if (quote.stage === "quoted") {
    if (quote.valid_until && daysUntil(quote.valid_until, new Date(now)) < 0)
      return { kind: "act", section: "price", text: `The price expired ${fmtDate(quote.valid_until)}`, action: "Renew the price" };
    if (quote.viewed_at) return { kind: "wait", section: "outcome", text: `Customer opened the quote ${fmtAgo(quote.viewed_at, now)}`, action: "Record their answer" };
    return { kind: "wait", section: "outcome", text: quote.sent_at ? `Sent ${fmtAgo(quote.sent_at, now)}, waiting for the customer` : "Waiting for the customer", action: "Record their answer" };
  }

  const review = quote.offers?.filter((o) => o.needs_review).length ?? quote.offers_to_check;
  if (review) return { kind: "act", section: "offers", text: `Check ${plural(review, "offer")} read from email`, action: review === 1 ? "Check the offer" : "Check the offers" };
  const written = (kind: S["QuoteDraft"]["kind"]) => quote.drafts.filter((d) => d.kind === kind);
  const price = written("quote")[0];
  if (price && quote.sell_total != null)
    return { kind: "act", section: "price", text: `The quote for ${fmtMoney(quote.sell_total, quote.sell_currency)} is written. Approve it to send`, action: "Read and approve", to: `/approvals?id=${price.id}` };
  if (quote.sell_total != null) return { kind: "act", section: "price", text: `Priced at ${fmtMoney(quote.sell_total, quote.sell_currency)}, not sent yet`, action: "Send to customer" };

  const requests = written("rate_request");
  if (requests.length && !quote.offer_count)
    return { kind: "act", section: "vendors", text: `${plural(requests.length, "rate request")} written. Approve to send`, action: "Read and approve", to: `/approvals?id=${requests[0].id}` };

  if (!quote.asked_count && !quote.offer_count) {
    if (quote.missing.length)
      return { kind: "act", section: "request", text: `Find out the ${listWords(quote.missing.map(fieldWord))}`, action: "Complete the request" };
    const unchecked = quote.field_meta ? uncheckedFields(quote as S["QuoteOut"]).length : 0;
    if (unchecked) return { kind: "act", section: "request", text: `Check ${plural(unchecked, "value")} read by AI`, action: "Check the request" };
    return { kind: "act", section: "vendors", text: "Ask vendors for rates", action: "Choose vendors" };
  }
  const waiting = quote.rate_requests ? quote.rate_requests.filter((r) => ["queued", "sent", "viewed"].includes(r.status)) : null;
  if (quote.offer_count) {
    const others = waiting?.length ? `, ${waiting.length} still to answer` : "";
    return { kind: "act", section: "offers", text: `${quote.offer_count === 1 ? "Price the 1 offer you have" : `Choose from ${quote.offer_count} offers`}${others}`, action: quote.offer_count === 1 ? "See the offer" : "Compare offers" };
  }
  if (waiting && !waiting.length) return { kind: "act", section: "vendors", text: "Every vendor declined. Ask others.", action: "Choose vendors" };
  const late = waiting?.filter((r) => r.respond_by && toDate(r.respond_by).getTime() < now).length ?? 0;
  if (late) return { kind: "act", section: "vendors", text: `${plural(late, "vendor")} missed the deadline`, action: "Remind them" };
  return { kind: "wait", section: "vendors", text: `Waiting for ${plural(waiting?.length ?? quote.asked_count, "vendor")}`, action: "See who answered" };
}
