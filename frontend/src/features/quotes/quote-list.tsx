import { Link, useNavigate } from "react-router-dom";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { fmtMoney } from "@/lib/format";
import { QUOTE_KIND, QUOTE_STAGE } from "@/lib/labels";
import { Avatar, Deadline, Ref, Route, Tag } from "@/ui";
import { fmtRate, marginOf } from "./money";
import { nextStep, type NextStep } from "./next-step";

type Row = S["QuoteRow"];

export const customerOf = (row: Pick<Row, "customer" | "contact_name" | "contact_email">) => row.customer?.name ?? row.contact_name ?? row.contact_email ?? "No customer yet";

/** The one line that says what to do. Yellow only when it is ours to do. */
export function StepText({ step, className }: { step: NextStep; className?: string }) {
  return (
    <span className={cn("flex min-w-0 items-center gap-1.5 text-sm", step.kind === "act" ? "font-medium" : "text-muted", className)}>
      {step.kind === "act" && <span className="size-2 shrink-0 rounded-[1px] bg-flag ring-1 ring-inset ring-ink/20" role="img" aria-label="Needs us" />}
      <span className="truncate">{step.text}</span>
    </span>
  );
}

export function answered(row: Pick<Row, "asked_count" | "offer_count">): string {
  if (row.asked_count) return `${Math.min(row.offer_count, row.asked_count)} of ${row.asked_count} answered`;
  return row.offer_count ? `${row.offer_count} added by hand` : "None asked";
}

export function MarginText({ sell, cost, className }: { sell: number | null; cost: number | null; className?: string }) {
  const margin = marginOf(sell, cost);
  if (!margin) return null;
  return (
    <span className={cn("num text-sm", { ok: "text-muted", thin: "font-medium text-flag-text", loss: "font-medium text-over" }[margin.level], className)}>
      {margin.level === "loss" ? "Loss " : ""}{margin.marginPct == null ? "" : `${fmtRate(Math.abs(margin.marginPct))}${margin.level === "loss" ? "" : " margin"}`}
    </span>
  );
}

const isActive = (row: Row) => row.stage !== "won" && row.stage !== "lost";

export function QuoteList({ rows, base }: { rows: Row[]; base: string }) {
  const navigate = useNavigate();
  return (
    <div className="rounded border border-line bg-panel">
      <table className="data-table hidden table-fixed md:table">
        <colgroup>
          <col className="w-[19%]" /><col className="w-[23%]" /><col className="w-[24%]" /><col className="w-[13%]" /><col className="w-[12%]" /><col className="w-[9%]" />
        </colgroup>
        <thead>
          <tr><th scope="col">Quote</th><th scope="col">Route and goods</th><th scope="col">What is next</th><th scope="col">Vendors</th><th scope="col" className="!text-right">Price</th><th scope="col" className="!text-right">Due</th></tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} data-link onClick={(e) => { if (!(e.target as HTMLElement).closest("a, button")) navigate(`/quotes/${row.id}`); }} className={cn("[&>td]:!h-[60px]", !isActive(row) && "text-muted")}>
              <td>
                <Link to={`/quotes/${row.id}`} className="block truncate text-base font-medium text-ink hover:text-action">{customerOf(row)}</Link>
                <span className="flex items-center gap-1.5 text-muted"><Ref className="text-xs">{row.ref}</Ref>{row.kind !== "freight" && <span>{QUOTE_KIND[row.kind]}</span>}</span>
              </td>
              <td>
                <span className="flex"><Route from={row.origin} to={row.destination} mode={row.mode} /></span>
                <span className="block truncate text-muted">{row.commodity || "Goods not known yet"}</span>
              </td>
              <td>
                <StepText step={nextStep(row)} />
                <Tag tone={QUOTE_STAGE[row.stage].tone} className="mt-1 h-[18px]">{QUOTE_STAGE[row.stage].label}</Tag>
              </td>
              <td>
                <span className="num block truncate">{answered(row)}</span>
                {row.best_offer != null && <span className="num block truncate text-muted">Best {fmtMoney(row.best_offer, base)}</span>}
              </td>
              <td className="text-right">
                {row.sell_total != null ? <><span className="num block truncate font-medium text-ink">{fmtMoney(row.sell_total, row.sell_currency)}</span><MarginText sell={row.sell_total} cost={row.cost_total} /></> : <span className="text-muted">Not priced</span>}
              </td>
              <td>
                <span className="flex items-center justify-end gap-2.5">
                  {isActive(row) && <Deadline at={row.due_at} />}
                  {row.owner && <Avatar name={row.owner.name} size={22} />}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <ul className="divide-y divide-line md:hidden">
        {rows.map((row) => (
          <li key={row.id}>
            <Link to={`/quotes/${row.id}`} className="block px-4 py-3 active:bg-sunken">
              <span className="flex items-center justify-between gap-3">
                <span className="truncate text-md font-medium">{customerOf(row)}</span>
                {isActive(row) && <Deadline at={row.due_at} />}
              </span>
              <span className="mt-0.5 flex text-sm"><Route from={row.origin} to={row.destination} mode={row.mode} /></span>
              <StepText step={nextStep(row)} className="mt-1.5" />
              <span className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">
                <Ref className="text-xs">{row.ref}</Ref>
                <Tag tone={QUOTE_STAGE[row.stage].tone} className="h-5">{QUOTE_STAGE[row.stage].label}</Tag>
                {row.sell_total != null ? <span className="num text-ink">{fmtMoney(row.sell_total, row.sell_currency)}</span> : row.best_offer != null && <span className="num">Best {fmtMoney(row.best_offer, base)}</span>}
                <MarginText sell={row.sell_total} cost={row.cost_total} />
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
