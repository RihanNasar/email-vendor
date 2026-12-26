/** The price being built. Kept apart from the form so the rules around it can be tested. */
import type { S } from "@/api/client";
import { buildSellLines, chargeKey, convert, type Markup, type Rates, round2, sumLines } from "./money";
import { dayFromNow } from "./time";

export interface PriceRow { label: string; amount: number; cost: number | null }
export interface PriceDraft {
  offerId: number | null;
  currency: string;
  markup: Markup;
  rows: PriceRow[];
  validUntil: string;
  terms: string;
  /** Amounts no longer follow the markup, because someone typed over them. */
  byHand: boolean;
  dirty: boolean;
}

type Offer = S["OfferOut"];
export interface Context { rates: Rates; base: string; validDays: number }

export const costIn = (offer: Offer | undefined, currency: string, { rates, base }: Context) => (offer ? convert(offer.total, offer.currency, currency, rates, base) : null);

function rowsFrom(offer: Offer, currency: string, markup: Markup, ctx: Context): PriceRow[] {
  const cost = costIn(offer, currency, ctx);
  if (cost == null) return offer.lines.map((l) => ({ label: l.label, amount: 0, cost: null }));
  const share = offer.total ? cost / offer.total : 0;
  return buildSellLines(offer.lines, cost, markup).map((l, i) => ({ ...l, cost: round2(offer.lines[i].amount * share) }));
}

const earlier = (a: string, b?: string | null) => (b && b < a ? b : a);

export function startPrice(quote: S["QuoteOut"], offer: Offer | undefined, ctx: Context): PriceDraft {
  const currency = quote.sell_total != null ? quote.sell_currency : ctx.base;
  const markup: Markup = { type: "percent", value: quote.default_markup_pct };
  const today = dayFromNow(0);
  const usual = dayFromNow(ctx.validDays);
  // A vendor's price that has already run out can't set the limit; the form warns about it instead.
  const validUntil = offer?.valid_until && offer.valid_until >= today ? earlier(usual, offer.valid_until) : usual;
  return {
    offerId: offer?.id ?? null, currency, markup, validUntil, terms: quote.terms ?? "", byHand: false, dirty: true,
    rows: offer ? rowsFrom(offer, currency, markup, ctx) : [{ label: "", amount: 0, cost: null }],
  };
}

/** Reopen what was saved. Each line finds its cost again by name. */
export function savedPrice(quote: S["QuoteOut"], ctx: Context): PriceDraft {
  const offer = quote.offers.find((o) => o.id === quote.selected_offer_id);
  const cost = costIn(offer, quote.sell_currency, ctx);
  const share = offer?.total && cost != null ? cost / offer.total : null;
  const left = [...(offer?.lines ?? [])];
  const rows = quote.sell_lines.map((l) => {
    const at = left.findIndex((c) => chargeKey(c.label) === chargeKey(l.label));
    const match = at >= 0 ? left.splice(at, 1)[0] : undefined;
    return { label: l.label, amount: l.amount, cost: match && share != null ? round2(match.amount * share) : null };
  });
  const total = sumLines(quote.sell_lines);
  return {
    offerId: quote.selected_offer_id, currency: quote.sell_currency, rows, validUntil: quote.valid_until ?? "", terms: quote.terms ?? "", dirty: false, byHand: false,
    markup: { type: "percent", value: cost ? Math.round((total / cost - 1) * 1000) / 10 : quote.default_markup_pct },
  };
}

/** Changing the markup or the currency works the lines out again from the vendor's charges. */
export function reprice(draft: PriceDraft, offer: Offer | undefined, patch: Partial<Pick<PriceDraft, "markup" | "currency">>, ctx: Context): PriceDraft {
  const next = { ...draft, ...patch, dirty: true };
  if (!offer) return next;
  return { ...next, byHand: false, rows: rowsFrom(offer, next.currency, next.markup, ctx) };
}

export function priceProblem(draft: PriceDraft): string | null {
  const lines = draft.rows.filter((r) => r.label.trim() || r.amount);
  if (sumLines(lines) <= 0) return "Enter a price first";
  if (lines.some((l) => !l.label.trim())) return "Name every charge";
  if (draft.validUntil && draft.validUntil < dayFromNow(0)) return "Choose a date that has not passed";
  return null;
}

export const toPriceIn = (d: PriceDraft): S["PriceIn"] => ({
  offer_id: d.offerId, currency: d.currency, valid_until: d.validUntil || null, terms: d.terms.trim() || null,
  lines: d.rows.filter((r) => r.label.trim() || r.amount).map((r) => ({ label: r.label.trim(), amount: r.amount })),
});
