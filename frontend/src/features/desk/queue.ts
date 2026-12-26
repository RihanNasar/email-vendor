/** Everything waiting for a person, in one line, whatever kind of thing it is. */
import type { S } from "@/api/client";
import { showAddress } from "@/lib/address";

export type Kind = "thread" | "draft" | "invoice" | "quote" | "shipment" | "vendor" | "rates" | "customer-invoice";
export interface Job {
  key: string;
  kind: Kind;
  id: number;
  title: string;
  detail: string;
  party: string | null;
  due_at: string | null;
  severity: S["DeskItem"]["severity"];
  action: string;
  href: string;
}
export interface Section { key: "late" | "approve" | "next" | "later"; label: string; jobs: Job[] }

const DESK_DRAFTS = "approvals";

export const countJobs = (desk: Pick<S["DeskOut"], "items" | "pending_approvals">) =>
  desk.items.filter((i) => i.key !== DESK_DRAFTS).length + (desk.items.some((i) => i.key === DESK_DRAFTS) ? desk.pending_approvals : 0);

/** "thread-6" is conversation 6. Null for anything this screen cannot open. */
export function parseKey(key: string | null): { kind: Kind; id: number } | null {
  const found = /^(thread|draft|customer-invoice|invoice|quote|shipment|vendor|rates)-(\d+)$/.exec(key ?? "");
  return found && { kind: found[1] as Kind, id: Number(found[2]) };
}

/** What is late first, then yes or no questions, then what is coming up. */
export function buildQueue(items: S["DeskItem"][], drafts: S["OutboxOut"][]): Section[] {
  const jobs = items.flatMap((i): Job[] => {
    const at = parseKey(i.key);
    return at ? [{ ...at, key: i.key, title: i.title, detail: i.detail, party: i.party ?? null, due_at: i.due_at ?? null, severity: i.severity, action: i.action, href: i.href }] : [];
  });
  const letters = drafts.map((d): Job => ({
    key: `draft-${d.id}`, kind: "draft", id: d.id, title: d.title, detail: d.reason || d.subject, party: d.to_emails[0] ? showAddress(d.to_emails[0]) : null,
    due_at: null, severity: "soon", action: "Read and send", href: `/approvals?id=${d.id}`,
  }));
  const sections: Section[] = [
    { key: "late", label: "Late", jobs: jobs.filter((j) => j.severity === "over") },
    { key: "approve", label: "Ready to send", jobs: letters },
    { key: "next", label: "Coming up", jobs: jobs.filter((j) => j.severity === "soon") },
    { key: "later", label: "No rush", jobs: jobs.filter((j) => j.severity === "info") },
  ];
  return sections.filter((s) => s.jobs.length);
}

/** Where to go once `key` is dealt with: the next one that is still there, else the last one before it. */
export function nextAfter(before: string[], key: string, still: string[]): string | null {
  const at = before.indexOf(key);
  if (at < 0) return still.find((k) => k !== key) ?? null;
  return before.slice(at + 1).find((k) => still.includes(k)) ?? before.slice(0, at).reverse().find((k) => still.includes(k)) ?? still.find((k) => k !== key) ?? null;
}

export function headline(late: number, rest: number): string {
  if (!late && !rest) return "All clear";
  if (!late) return `Nothing late, ${rest} to do`;
  return rest ? `${late} late, ${rest} more to do` : `${late} late, then you are done`;
}
