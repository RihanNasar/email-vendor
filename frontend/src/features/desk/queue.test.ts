import { describe, expect, it } from "vitest";
import type { S } from "@/api/client";
import { buildQueue, countJobs, headline, nextAfter, parseKey } from "./queue";

const item = (key: string, severity: S["DeskItem"]["severity"]) => ({ key, severity, group: "decide", title: key, detail: "", party: null, due_at: null, amount: null, currency: null, action: "Open", href: "/" }) as S["DeskItem"];
const draft = (id: number) => ({ id, title: `Draft ${id}`, reason: "", subject: "Hello", to_emails: ["a@b.example"] }) as S["OutboxOut"];

describe("the queue on Today", () => {
  const items = [item("vendor-2", "info"), item("quote-3", "soon"), item("thread-6", "over"), item("approvals", "soon")];
  it("puts late first and swaps the approvals line for the letters themselves", () => {
    const sections = buildQueue(items, [draft(1), draft(2)]);
    expect(sections.map((s) => [s.key, s.jobs.map((j) => j.key)])).toEqual([["late", ["thread-6"]], ["approve", ["draft-1", "draft-2"]], ["next", ["quote-3"]], ["later", ["vendor-2"]]]);
  });
  it("counts each waiting letter as one job", () => {
    expect(countJobs({ items, pending_approvals: 9 })).toBe(12);
    expect(countJobs({ items: items.slice(0, 3), pending_approvals: 9 })).toBe(3);
  });
  it("goes on to the next one that is still open", () => {
    expect(nextAfter(["a", "b", "c", "d"], "b", ["a", "d"])).toBe("d");
    expect(nextAfter(["a", "b", "c"], "c", ["a", "b"])).toBe("b");
    expect(nextAfter(["a"], "a", [])).toBeNull();
    expect(nextAfter([], "x", ["a"])).toBe("a");
  });
  it("reads only addresses it knows", () => {
    expect(parseKey("draft-12")).toEqual({ kind: "draft", id: 12 });
    expect(parseKey("approvals")).toBeNull();
    expect(parseKey("quote-1/../x")).toBeNull();
  });
  it("says how the day looks", () => {
    expect(headline(0, 0)).toBe("All clear");
    expect(headline(0, 4)).toBe("Nothing late, 4 to do");
    expect(headline(7, 11)).toBe("7 late, 11 more to do");
  });
});
