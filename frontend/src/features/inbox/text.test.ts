import { describe, expect, it } from "vitest";
import { snoozeChoices } from "./snooze";
import { findEvidence, linkify, othersOn, parseAddresses, splitQuoted } from "./text";

describe("quoted history", () => {
  it("folds a reply header and everything under it", () =>
    expect(splitQuoted("Rate is fine.\n\nOn Mon, 4 Jan 2026 at 10:00, Sam <sam@x.com> wrote:\n> Hello")).toEqual({
      own: "Rate is fine.", quoted: "On Mon, 4 Jan 2026 at 10:00, Sam <sam@x.com> wrote:\n> Hello",
    }));
  it("handles a header wrapped over two lines", () => expect(splitQuoted("Yes\n\nOn Mon, 4 Jan 2026 at 10:00, Sam Someone\n<sam@x.com> wrote:\n> Hi").own).toBe("Yes"));
  it("handles Outlook headers", () => expect(splitQuoted("Approved\n\nFrom: Sam\nSent: Monday\nTo: Ops\n\nOld").own).toBe("Approved"));
  it("does not fold a bare forward away", () => expect(splitQuoted("From: Sam\nSent: Monday\nTo: Ops\n\nPlease quote").quoted).toBe(""));
  it("leaves ordinary text alone", () => expect(splitQuoted("On arrival we need customs.\nFrom: Jeddah")).toEqual({ own: "On arrival we need customs.\nFrom: Jeddah", quoted: "" }));
});

describe("links", () => {
  it("keeps the full stop out of the link", () =>
    expect(linkify("See https://x.com/a. Thanks")).toEqual([{ text: "See " }, { text: "https://x.com/a", href: "https://x.com/a" }, { text: ". Thanks" }]));
  it("links addresses", () => expect(linkify("a@b.com")[0].href).toBe("mailto:a@b.com"));
  it("never makes a script link", () => expect(linkify("javascript:alert(1)")).toEqual([{ text: "javascript:alert(1)" }]));
});

describe("evidence", () => {
  it("ignores line breaks", () => expect(findEvidence("weight is 12\n 400 kg total", "12 400 kg")).toEqual([10, 20]));
  it("treats symbols as text", () => expect(findEvidence("cost (USD) 5", "(USD)")).toEqual([5, 10]));
  it("is null when the words are not there", () => expect(findEvidence("hello", "world")).toBeNull());
});

describe("addresses", () => {
  it("reads pasted contacts", () => expect(parseAddresses("Layla <l@x.com>; ops@y.com nope")).toEqual(["l@x.com", "ops@y.com", "nope"]));
  it("replies to all without us or the sender", () =>
    expect(othersOn({ from_email: "a@x.com", to_emails: ["Us@me.com", "b@x.com"], cc_emails: ["c@x.com", "b@x.com"] }, new Set(["us@me.com"]))).toEqual(["b@x.com", "c@x.com"]));
  it("copies only the cc line when our own address is unknown", () =>
    expect(othersOn({ from_email: "a@x.com", to_emails: ["us@me.com"], cc_emails: ["c@x.com"] }, new Set())).toEqual(["c@x.com"]));
});

describe("snooze times", () => {
  it("offers no past or repeated times", () => {
    for (const now of [new Date(2026, 0, 4, 9), new Date(2026, 0, 5, 15), new Date(2026, 0, 9, 23, 30)]) {
      const times = snoozeChoices(now).map((c) => c.at.getTime());
      expect(Math.min(...times)).toBeGreaterThan(now.getTime());
      expect(new Set(times).size).toBe(times.length);
    }
  });
  it("means the coming Monday", () => expect(snoozeChoices(new Date(2026, 0, 9, 10)).find((c) => c.label === "Monday morning")?.at).toEqual(new Date(2026, 0, 12, 8)));
});
