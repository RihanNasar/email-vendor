import type { S } from "@/api/client";

export type LineState = "ok" | "over" | "new" | "less" | "unbilled" | "unknown";
export interface CompareRow { label: string; agreedAs?: string; agreed: number | null; billed: number | null; state: LineState; ref?: S["RateRef"] | null }

const NOISE = new Set(["fee", "fees", "charge", "charges", "cost", "surcharge", "the", "for", "of", "and", "per"]);
const words = (label: string) => label.toLowerCase().split(/[^a-z0-9]+/).filter((w) => w && !NOISE.has(w));

/** How alike two charge names are, 0 to 1. */
function likeness(a: string, b: string): number {
  const [x, y] = [words(a), words(b)];
  if (!x.length || !y.length) return 0;
  return x.filter((w) => y.includes(w)).length / Math.max(x.length, y.length);
}

/**
 * Puts what was billed next to what was agreed, for reading only: the server decides what is wrong
 * (findings), and this never contradicts it. A line the server flagged as new is never paired up.
 */
export function compareLines(invoice: Pick<S["InvoiceOut"], "lines" | "expected_lines" | "findings">): CompareRow[] {
  const agreed = invoice.expected_lines.map((line) => ({ ...line, used: false }));
  const finding = (label: string, kind: string) => invoice.findings.find((f) => f.kind === kind && f.label.toLowerCase() === label.toLowerCase());
  const pairs: (number | null)[] = invoice.lines.map(() => null);
  const pass = (fits: (line: S["ChargeLine"], other: S["ChargeLine"]) => boolean) =>
    invoice.lines.forEach((line, i) => {
      if (pairs[i] != null || finding(line.label, "new_charge")) return;
      const at = agreed.findIndex((other) => !other.used && fits(line, other));
      if (at >= 0) { pairs[i] = at; agreed[at].used = true; }
    });
  pass((a, b) => a.label.trim().toLowerCase() === b.label.trim().toLowerCase());
  pass((a, b) => likeness(a.label, b.label) >= 0.5);
  pass((a, b) => a.amount === b.amount);

  const rows = invoice.lines.map((line, i): CompareRow => {
    const match = pairs[i] == null ? null : agreed[pairs[i]!];
    const state: LineState = finding(line.label, "new_charge") ? "new"
      : finding(line.label, "amount") ? "over"
      : !match ? "unknown"
      : line.amount < match.amount - 0.005 ? "less" : "ok";
    return { label: line.label, agreedAs: match && match.label.toLowerCase() !== line.label.toLowerCase() ? match.label : undefined, agreed: match?.amount ?? null, billed: line.amount, state, ref: match?.ref };
  });
  return [...rows, ...agreed.filter((a) => !a.used).map((a): CompareRow => ({ label: a.label, agreed: a.amount, billed: null, state: "unbilled", ref: a.ref }))];
}
