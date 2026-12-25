import { describe, expect, it } from "vitest";
import { parseContainer } from "./container";
import { daysUntil, fmtMoney, timeLeft, toDate } from "./format";

describe("container numbers", () => {
  it("accepts the ISO 6346 example", () => expect(parseContainer("CSQU 305438-3")).toMatchObject({ owner: "CSQU", serial: "305438", digit: "3", valid: true }));
  it("says which digit was expected", () => expect(parseContainer("CSQU3054384")).toMatchObject({ valid: false, expected: "3" }));
  it("ignores other text", () => expect(parseContainer("MAEU123")).toBeNull());
});

describe("dates", () => {
  it("keeps a calendar day on that day in every time zone", () => expect(toDate("2026-01-04").getDate()).toBe(4));
  it("counts days across midnight", () => expect(daysUntil("2026-01-05", new Date(2026, 0, 4, 23, 59))).toBe(1));
  it("puts deadlines in words", () => {
    const now = Date.parse("2026-01-04T10:00:00Z");
    expect(timeLeft("2026-01-04T10:42:00Z", now)).toEqual({ text: "42m left", level: "soon" });
    expect(timeLeft("2026-01-04T09:42:00Z", now)).toEqual({ text: "18m over", level: "over" });
  });
});

describe("money", () => {
  it("shows cents only when there are any", () => {
    expect(fmtMoney(2450, "USD")).toBe("USD 2,450");
    expect(fmtMoney(2450.5, "AED")).toBe("AED 2,450.50");
  });
});
