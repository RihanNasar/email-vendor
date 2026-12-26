import { describe, expect, it } from "vitest";
import { latest, trackingNote } from "./tracking";
import { replaceable } from "./problem";
import { rateText, rowText } from "@/features/rates/link";

const event = (sure: "ACT" | "EST", text: string, place: string | null = "Jeddah") => ({ on: "2026-03-01", sure, text, place, vessel: null, box: null });
const tracked = (events: ReturnType<typeof event>[], more = {}) => ({ carrier: "Maersk", checked_at: "2026-02-01T00:00:00Z", error: null, can_check: true, events, ...more });

describe("carrier tracking", () => {
  it("does not pass an expected arrival off as news", () => {
    const t = tracked([event("EST", "Arrived"), event("ACT", "Departed", "Shanghai")]);
    expect(latest(t)?.text).toBe("Departed");
    expect(trackingNote(t)).toBe("Departed, Shanghai");
    expect(trackingNote(tracked([event("EST", "Arrived")]))).toBe("No news yet");
    expect(trackingNote(tracked([], { checked_at: null }))).toBe("Not asked yet");
  });
});

describe("somebody else for the job", () => {
  it("only while another vendor could still do it", () => {
    expect(replaceable({ exception_kind: "driver", status: "booked", mode: "sea" })).toBe(true);
    expect(replaceable({ exception_kind: "vehicle", status: "in_transit", mode: "road" })).toBe(true);
    expect(replaceable({ exception_kind: "driver", status: "in_transit", mode: "sea" })).toBe(false);
    expect(replaceable({ exception_kind: "customs", status: "booked", mode: "road" })).toBe(false);
    expect(replaceable({ exception_kind: null, status: "booked", mode: "road" })).toBe(false);
  });
});

describe("where a price stands", () => {
  it("speaks of cells in a spreadsheet and lines in a PDF", () => {
    const ref = { sheet_id: 1, filename: "Q1", row: 5, how: null };
    expect(rateText({ ...ref, tab: "FCL", cell: "E5" })).toBe("Q1, tab FCL, cell E5");
    expect(rateText({ ...ref, tab: "Page 2", cell: "line 5, column 3" })).toBe("Q1, page 2, line 5, column 3");
    expect(rowText("Page 2", 5)).toBe("Page 2, line 5");
    expect(rowText("FCL", 5)).toBe("FCL, row 5");
  });
});
