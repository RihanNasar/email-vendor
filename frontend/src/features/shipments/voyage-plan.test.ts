import { describe, expect, it } from "vitest";
import { progressOf } from "@/map";
import { planWindow } from "./voyage-plan";

const TODAY = "2026-06-15";
describe("planWindow", () => {
  it("covers the first departure and the last free day", () => {
    const w = planWindow([{ etd: "2026-06-01", eta: "2026-06-20", free_time: { last_free_day: "2026-06-27" } as never }], TODAY);
    expect(w).toEqual({ from: "2026-05-31", days: 30 });
  });
  it("does not let one odd date squeeze everything else", () => {
    const w = planWindow([{ etd: "2025-01-01", eta: "2027-01-01", free_time: null }], TODAY);
    expect(w.days).toBeLessThan(60);
  });
  it("still has a scale with no dates at all", () => expect(planWindow([], TODAY).days).toBeGreaterThan(7));
});

describe("progressOf", () => {
  const step = (code: string, done_at: string | null) => ({ code, done_at }) as never;
  const now = new Date(2026, 5, 15, 12);
  it("goes by the dates while it is moving", () => {
    expect(progressOf({ status: "in_transit", etd: "2026-06-05", eta: "2026-06-25", milestones: [] }, now)).toBeCloseTo(0.5);
    expect(progressOf({ status: "in_transit", etd: "2026-06-01", eta: "2026-06-25", milestones: [step("departed", "2026-06-05T08:00:00Z")] }, now)).toBeCloseTo(0.5);
  });
  it("never claims it has arrived before somebody says so", () => expect(progressOf({ status: "in_transit", etd: "2026-05-01", eta: "2026-06-01", milestones: [] }, now)).toBeLessThan(1));
  it("knows the ends, and when it cannot know", () => {
    expect(progressOf({ status: "booked", etd: null, eta: null, milestones: [] }, now)).toBe(0);
    expect(progressOf({ status: "customs", etd: null, eta: null, milestones: [] }, now)).toBe(1);
    expect(progressOf({ status: "in_transit", etd: null, eta: null, milestones: [] }, now)).toBeNull();
  });
});
