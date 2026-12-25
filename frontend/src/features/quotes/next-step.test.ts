import { describe, expect, it } from "vitest";
import type { S } from "@/api/client";
import { listWords, nextStep } from "./next-step";

const now = new Date("2026-06-10T12:00:00Z").getTime();
const row: S["QuoteRow"] = {
  id: 1, ref: "Q-1", kind: "freight", stage: "new", origin: "Shanghai", destination: "Jeddah", commodity: "Tiles", mode: "sea", customer: null,
  contact_name: null, contact_email: null, owner: null, due_at: null, created_at: "2026-06-10T09:00:00Z", sent_at: null, valid_until: null,
  sell_currency: "USD", sell_total: null, cost_total: null, missing: [], asked_count: 0, offer_count: 0, best_offer: null, goods: "Tiles", best_offer_needs_review: false, offers_to_check: 0, drafts: [],
};
const step = (patch: Parameters<typeof nextStep>[0] | object) => nextStep({ ...row, ...patch }, now);

describe("nextStep", () => {
  it("walks a request to the customer", () => {
    expect(step({ missing: ["weight_kg", "ready_on"] })).toMatchObject({ section: "request", kind: "act", text: "Find out the weight and ready date" });
    expect(step({})).toMatchObject({ section: "vendors", text: "Ask vendors for rates" });
    expect(step({ stage: "sourcing", asked_count: 5 })).toMatchObject({ kind: "wait", text: "Waiting for 5 vendors" });
    expect(step({ stage: "sourcing", asked_count: 5, offer_count: 2 })).toMatchObject({ section: "offers", kind: "act" });
    expect(step({ stage: "sourcing", sell_total: 2500 })).toMatchObject({ section: "price", text: "Priced at USD 2,500, not sent yet" });
    expect(step({ stage: "quoted", sent_at: "2026-06-10T10:00:00Z" })).toMatchObject({ kind: "wait", text: "Sent 2h ago, waiting for the customer" });
  });
  it("points to what the agents wrote", () => {
    expect(step({ asked_count: 2, drafts: [{ id: 7, kind: "rate_request" }, { id: 8, kind: "rate_request" }] })).toMatchObject({ kind: "act", text: "2 rate requests written. Approve to send", to: "/approvals?id=7" });
    expect(step({ stage: "sourcing", asked_count: 2, offer_count: 2, sell_total: 2500, drafts: [{ id: 9, kind: "quote" }] })).toMatchObject({ section: "price", to: "/approvals?id=9" });
  });
  it("speaks up when a price has run out", () => {
    expect(step({ stage: "quoted", valid_until: "2026-06-08" })).toMatchObject({ kind: "act", section: "price" });
    expect(step({ stage: "quoted", valid_until: "2026-06-10" }).kind).toBe("wait");
  });
  it("puts an unchecked AI offer before the price built on it", () => {
    expect(step({ stage: "sourcing", sell_total: 2500, offer_count: 1, offers: [{ needs_review: true }] })).toMatchObject({ section: "offers" });
  });
  it("shortens long lists", () => expect(listWords(["a", "b", "c", "d"])).toBe("a, b and 2 more"));
});
