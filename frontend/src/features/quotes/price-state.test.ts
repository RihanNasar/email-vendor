import { describe, expect, it } from "vitest";
import type { S } from "@/api/client";
import { sumLines } from "./money";
import { costIn, priceProblem, reprice, savedPrice, startPrice, toPriceIn } from "./price-state";
import { dayFromNow } from "./time";

const ctx = { rates: { EUR: 1.1 }, base: "USD", validDays: 14 };
const offer = { id: 7, currency: "EUR", total: 1000, lines: [{ label: "Ocean freight", amount: 900 }, { label: "THC", amount: 100 }], valid_until: null } as unknown as S["OfferOut"];
const quote = { sell_currency: "USD", sell_total: null, sell_lines: [], terms: null, default_markup_pct: 10, offers: [offer], selected_offer_id: null, valid_until: null } as unknown as S["QuoteOut"];

describe("building a price", () => {
  it("starts from the vendor's lines, converted and marked up", () => {
    const d = startPrice(quote, offer, ctx);
    expect(d.currency).toBe("USD");
    expect(d.rows.map((r) => r.cost)).toEqual([990, 110]);
    expect(sumLines(d.rows)).toBe(1210);
    expect(d.validUntil).toBe(dayFromNow(14));
  });
  it("does not promise a price for longer than the vendor does", () => {
    expect(startPrice(quote, { ...offer, valid_until: dayFromNow(5) }, ctx).validUntil).toBe(dayFromNow(5));
    expect(startPrice(quote, { ...offer, valid_until: dayFromNow(-5) }, ctx).validUntil).toBe(dayFromNow(14));
  });
  it("reworks the lines for a new markup or currency", () => {
    const d = reprice(startPrice(quote, offer, ctx), offer, { markup: { type: "fixed", value: 50 }, currency: "EUR" }, ctx);
    expect(sumLines(d.rows)).toBe(1050);
    expect(costIn(offer, "EUR", ctx)).toBe(1000);
  });
  it("leaves amounts empty when there is no rate instead of inventing them", () => {
    const d = reprice(startPrice(quote, offer, ctx), offer, { currency: "INR" }, ctx);
    expect(d.rows.every((r) => r.amount === 0 && r.cost === null)).toBe(true);
    expect(priceProblem(d)).toBe("Enter a price first");
  });
  it("reopens a saved price with its real markup", () => {
    const d = savedPrice({ ...quote, sell_total: 1375, selected_offer_id: 7, sell_lines: [{ label: "Sea freight", amount: 1265 }, { label: "Our fee", amount: 110 }] }, ctx);
    expect(d.markup.value).toBe(25);
    expect(d.rows.map((r) => r.cost)).toEqual([990, null]);
    expect(d.dirty).toBe(false);
    expect(toPriceIn(d)).toMatchObject({ offer_id: 7, currency: "USD", terms: null });
  });
});
