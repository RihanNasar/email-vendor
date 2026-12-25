import { useRef } from "react";
import { Link } from "react-router-dom";
import { ChevronRight, ShieldAlert } from "lucide-react";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { daysUntil, fmtDateTime, fmtMoney, timeLeft } from "@/lib/format";
import { useShortcuts } from "@/lib/shortcuts";
import { buttonClass, Tooltip } from "@/ui";

type Item = S["DeskItem"];

export const SECTIONS: { key: Item["group"]; label: string; short: string }[] = [
  { key: "overdue", label: "Late replies", short: "Late replies" },
  { key: "decide", label: "Needs your decision", short: "Decide" },
  { key: "award", label: "Quotes to move", short: "Quotes" },
  { key: "shipments", label: "Shipments off plan", short: "Shipments" },
  { key: "money", label: "Money", short: "Money" },
];

/** Everything to do, most urgent first inside each section. J and K walk down and up it. */
export function WorkList({ items }: { items: Item[] }) {
  const list = useRef<HTMLDivElement>(null);
  const move = (by: number) => {
    const actions = [...(list.current?.querySelectorAll<HTMLElement>("[data-desk-action]") ?? [])];
    const at = actions.indexOf(document.activeElement as HTMLElement);
    actions[at < 0 ? 0 : Math.min(actions.length - 1, Math.max(0, at + by))]?.focus();
  };
  useShortcuts({ j: () => move(1), k: () => move(-1) });
  const sections = SECTIONS.map((s) => ({ ...s, items: items.filter((i) => i.group === s.key) })).filter((s) => s.items.length);
  return (
    <div ref={list} className="space-y-6">
      {sections.map((section, at) => (
        <section key={section.key} aria-labelledby={`desk-${section.key}`}>
          <h2 id={`desk-${section.key}`} className="mb-1.5 flex items-baseline gap-2 px-1 text-xl">
            <span className={cn(section.key === "overdue" && "text-over")}>{section.label}</span>
            <span className="num font-sans text-sm font-normal text-muted">{section.items.length}</span>
          </h2>
          <ul className="divide-y divide-line rounded border border-line bg-panel">
            {section.items.map((item, i) => <WorkRow key={item.key} item={item} first={at === 0 && i === 0} />)}
          </ul>
        </section>
      ))}
    </div>
  );
}

function WorkRow({ item, first }: { item: Item; first: boolean }) {
  const said = `${item.title} ${item.detail}`;
  const suspicious = /suspicious/i.test(item.title); // may be fraud: must never pass for an ordinary reply
  return (
    <li className="relative grid grid-cols-[56px_minmax(0,1fr)] items-center gap-x-3 px-3 py-3 focus-within:bg-sunken hover:bg-sunken sm:grid-cols-[64px_minmax(0,1fr)_auto] sm:gap-x-4 sm:px-4">
      <TimeLeft item={item} />
      <div className="min-w-0">
        {/* On a phone the whole row is the target; from sm up there is a button. */}
        <Link to={item.href} tabIndex={-1} className="text-md font-medium leading-snug after:absolute after:inset-0 hover:underline sm:after:hidden">
          {suspicious && <ShieldAlert className="mr-1.5 inline size-[18px] -translate-y-px text-over" aria-label="Warning" />}{item.title}
        </Link>
        <p className="line-clamp-2 text-sm text-muted">
          {item.party && !said.includes(item.party) && <span className="text-ink">{item.party}: </span>}
          {item.detail}
          {item.amount != null && item.currency && !said.includes(fmtMoney(item.amount, item.currency)) && <span className="num text-ink">, {fmtMoney(item.amount, item.currency)}</span>}
        </p>
        <p aria-hidden className="mt-1 flex items-center gap-0.5 text-sm font-medium text-action sm:hidden">{item.action}<ChevronRight className="size-4" /></p>
      </div>
      <Link to={item.href} data-desk-action aria-label={`${item.action}: ${item.title}`} className={buttonClass(first ? "primary" : "secondary", "md", "min-w-32 max-sm:hidden")}>{item.action}</Link>
    </li>
  );
}

/** Things due by the end of a day are counted in days, everything else in hours. */
function remaining(due: string): { span: string; side: string; late: boolean; close: boolean } {
  if (due.endsWith("T23:59:00Z")) {
    const days = daysUntil(due.slice(0, 10));
    if (days === 0) return { span: "Today", side: "", late: false, close: true };
    return { span: `${Math.abs(days)}d`, side: days < 0 ? "late" : "left", late: days < 0, close: false };
  }
  const { text, level } = timeLeft(due);
  const span = text.replace(/ (over|left)$/, "");
  return { span, side: level === "over" ? "late" : "left", late: level === "over", close: !span.endsWith("d") };
}

/** The left edge reads like a departures board: how long, then which side of the deadline. */
function TimeLeft({ item }: { item: Item }) {
  const now = { span: "Now", side: "", late: item.severity === "over", close: item.severity === "soon" };
  const { span, side, late, close } = item.due_at ? remaining(item.due_at) : now;
  if (!item.due_at && item.severity === "info") return <span />;
  return (
    <Tooltip content={item.due_at && `Due ${fmtDateTime(item.due_at)}`}>
      <span className={cn("num self-start leading-none sm:self-center", late ? "text-over" : close ? "text-flag-text" : "text-muted")}>
        <span className="block whitespace-nowrap font-head text-xl font-semibold leading-6">{span}</span>
        {side && <span className="block text-xs">{side}</span>}
      </span>
    </Tooltip>
  );
}
