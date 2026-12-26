import { describe, expect, it } from "vitest";
import { buildSellLines, chargeKey, chargeRows, convert, fmtRate, lanePosition, marginOf, missingRates, sumLines } from "./money";

const rates = { AED: 0.2723, EUR: 1.08 };

describe("convert", () => {
  it("goes through the base currency", () => {
    expect(convert(1000, "AED", "USD", rates, "USD")).toBe(272.3);
    expect(convert(108, "USD", "EUR", rates, "USD")).toBe(100);
    expect(convert(1000, "AED", "EUR", rates, "USD")).toBe(252.13);
  });
  it("is unknown, not zero, without a rate", () => {
    expect(convert(1000, "INR", "USD", rates, "USD")).toBeNull();
    expect(convert(1000, "INR", "INR", rates, "USD")).toBe(1000);
    expect(missingRates(["INR", "USD", "AED", "INR"], rates, "USD")).toEqual(["INR"]);
  });
});

describe("buildSellLines", () => {
  const lines = [{ label: "Ocean freight", amount: 1850 }, { label: "THC", amount: 233.33 }, { label: "Docs", amount: 45 }];
  const cost = sumLines(lines);

  it("adds a percentage and still adds up to the cent", () => {
    const sell = buildSellLines(lines, cost, { type: "percent", value: 15 });
    expect(sumLines(sell)).toBe(2447.58);
    expect(sell[0].amount).toBeCloseTo(2127.5, 1);
  });
  it("spreads a fixed amount instead of showing it", () => {
    const sell = buildSellLines(lines, cost, { type: "fixed", value: 200 });
    expect(sell).toHaveLength(3);
    expect(sumLines(sell)).toBe(2328.33);
  });
  it("prices in another currency from the converted cost", () => {
    const sell = buildSellLines([{ label: "Trucking", amount: 1000 }], 272.3, { type: "percent", value: 10 });
    expect(sell).toEqual([{ label: "Trucking", amount: 299.53 }]);
  });
  it("keeps negative lines negative and survives an all-zero offer", () => {
    const sell = buildSellLines([{ label: "Freight", amount: 1000 }, { label: "Discount", amount: -100 }], 900, { type: "percent", value: 10 });
    expect(sell[1].amount).toBe(-110);
    expect(sumLines(sell)).toBe(990);
    expect(buildSellLines([{ label: "Freight", amount: 0 }], 0, { type: "fixed", value: 50 })).toEqual([{ label: "Freight", amount: 50 }]);
  });
});

describe("marginOf", () => {
  it("tells margin from markup", () => {
    const m = marginOf(1150, 1000)!;
    expect(fmtRate(m.markupPct)).toBe("15%");
    expect(fmtRate(m.marginPct)).toBe("13%");
    expect(m.level).toBe("ok");
  });
  it("flags a loss and a thin margin", () => {
    expect(marginOf(990, 1000)!.level).toBe("loss");
    expect(marginOf(1040, 1000)!.level).toBe("thin");
    expect(marginOf(0, 100)).toMatchObject({ amount: -100, marginPct: null, level: "loss" });
  });
  it("is unknown when the cost is", () => expect(marginOf(1000, null)).toBeNull());
});

describe("comparing offers", () => {
  it("lines up synonyms, adds repeats and leaves gaps empty", () => {
    const rows = chargeRows([
      { id: 1, lines: [{ label: "Sea freight", amount: 1000 }, { label: "Documentation fee", amount: 40 }] },
      { id: 2, lines: [{ label: "Congestion", amount: 10 }, { label: "Ocean Freight", amount: 900 }, { label: "ocean freight", amount: 50 }] },
    ]);
    expect(rows[0].key).toBe("ocean freight");
    expect(rows[0].amounts.get(2)).toBe(950);
    expect(rows.find((r) => r.key === "documentation")!.amounts.has(2)).toBe(false);
  });
  it("does not merge origin and destination handling", () => {
    expect(chargeKey("Origin THC")).not.toBe(chargeKey("Destination THC"));
    expect(chargeKey("Origin THC")).toBe(chargeKey("OTHC"));
    expect(chargeKey("Seefracht / Ocean freight")).toBe(chargeKey("Sea freight"));
    expect(chargeKey("D/O fee")).toBe("delivery order");
  });
  it("places an offer on the lane's past range", () => {
    const lane = { sample: 6, low: 1000, median: 1500, high: 2000 };
    expect(lanePosition(1200, lane)).toEqual({ pct: 20, note: "20% under usual" });
    expect(lanePosition(5000, lane)!.pct).toBe(100);
    expect(lanePosition(null, lane)).toBeNull();
    expect(lanePosition(1200, { ...lane, sample: 1 })).toBeNull();
  });
});
