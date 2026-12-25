import { describe, expect, it } from "vitest";
import { trackRecord } from "./track-record";

const agent = { mode: "ask" as const, allowed_modes: ["off", "ask", "auto"] as ("off" | "ask" | "auto")[], sent_30d: 0, approved_unedited_30d: 0, approved_edited_30d: 0, dismissed_30d: 0 };

describe("agent track record", () => {
  it("suggests more freedom after ten clean approvals", () => {
    expect(trackRecord({ ...agent, approved_unedited_30d: 14 })).toEqual({ text: "You approved the last 14 without changes", promote: true });
    expect(trackRecord({ ...agent, approved_unedited_30d: 9 }).promote).toBe(false);
  });
  it("does not when people keep correcting it", () => {
    expect(trackRecord({ ...agent, approved_unedited_30d: 12, approved_edited_30d: 3, dismissed_30d: 1 })).toEqual({ text: "In 30 days you approved 12 of 16 without changes, edited 3 and dismissed 1", promote: false });
  });
  it("never suggests a mode the agent may not have", () =>
    expect(trackRecord({ ...agent, allowed_modes: ["off", "ask"], approved_unedited_30d: 40 }).promote).toBe(false));
  it("stays quiet with no history", () => expect(trackRecord(agent).text).toBeNull());
});
