import { describe, expect, it } from "vitest";
import { asRead, toAmount } from "./row-dialog";

const lane = { index: 3, check: "hard to read", out: false, by: null, tab: "Page 1", row: 6, origin: "Shanghai", destination: "Jeddah", mode: "sea" as const, equipment: "40HC", unit: "container", currency: "USD", breaks: [], minimum: null, transit_days: null, free_days: null, valid_from: null, valid_until: null, carrier: null, remarks: null };
const freight = (amount: number | null) => [{ label: "Freight", amount, per: "container" as const, size: null, cell: "line 6, column 3" }];

describe("a row to check", () => {
  it("can only be confirmed when nothing is missing", () => {
    expect(asRead({ ...lane, charges: freight(1850) })).toMatchObject({ index: 3, tab: "Page 1", row: 6, charges: [{ amount: 1850 }] });
    expect(asRead({ ...lane, charges: freight(null) })).toBeNull();
    expect(asRead({ ...lane, origin: "", charges: freight(1850) })).toBeNull();
    expect(asRead({ ...lane, charges: [] })).toBeNull();
    expect(asRead({ ...lane, equipment: null, charges: freight(1850) })).toBeNull();
  });
  it("takes amounts the way people type them", () => {
    expect([toAmount("1,850.50"), toAmount("1850"), toAmount("0"), toAmount("12 to 18"), toAmount("")]).toEqual([1850.5, 1850, null, null, null]);
  });
});
