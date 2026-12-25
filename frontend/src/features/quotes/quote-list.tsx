import { Link, useNavigate } from "react-router-dom";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { fmtMoney } from "@/lib/format";
import { QUOTE_KIND, QUOTE_STAGE } from "@/lib/labels";
import { Avatar, Deadline, Ref, Route, Tag, TrustBox } from "@/ui";
import { fmtRate, marginOf } from "./money";
import { nextStep, type NextStep } from "./next-step";

type Row = S["QuoteRow"];

export const customerOf = (row: Pick<Row, "customer" | "contact_name" | "contact_email">) => row.customer?.name ?? row.contact_name ?? row.contact_email ?? "No customer yet";

/** The one line that says what to do. Yellow only when it is ours to do. */
export function StepText({ step, className, wrap }: { step: NextStep; className?: string; wrap?: boolean }) {
  return (
    <span className={cn("flex min-w-0 items-center gap-1.5 text-sm", step.kind === "act" ? "font-medium" : "text-muted", className)}>
      {step.kind === "act" && <span className="size-2.5 shrink-0 rounded-full bg-flag ring-1 ring-inset ring-ink/25" role="img" aria-label="Needs us" />}
      <span className={wrap ? undefined : "truncate"}>{step.text}</span>
    </span>
  );
}

export function answered(row: Pick<Row, "asked_count" | "offer_count">): string {
  if (row.asked_count) return `${Math.min(row.offer_count, row.asked_count)} of ${row.asked_count} answered`;
  return row.offer_count ? `${row.offer_count} added by hand` : "None asked";
}

/** A goods request often has no origin, because the vendor decides that. */
export function RowRoute({ row }: { row: Pick<Row, "kind" | "origin" | "destination" | "mode"> }) {
  if (row.kind === "supply" && !row.origin && row.destination) return <span className="truncate">To {row.destination}</span>;
  return <Route from={row.origin} to={row.destination} mode={row.mode} />;
}

export function BestOffer({ row, base }: { row: Row; base: string }) {
  if (row.best_offer == null) return null;
  const amount = fmtMoney(row.best_offer, base);
  return <span className="num inline-flex items-center gap-1.5 text-muted">Best {row.best_offer_needs_review ? <TrustBox trust="unverified" className="min-h-0 px-1 text-ink">{amount}</TrustBox> : amount}</span>;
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
    <div className="sheet">
      <table className="data-table hidden table-fixed md:table">
        <colgroup>
          <col className="w-[18%]" /><col className="w-[21%]" /><col className="w-[24%]" /><col className="w-[14%]" /><col className="w-[11%]" /><col className="w-[12%]" />
        </colgroup>
        <thead>
          <tr><th scope="col">Quote</th><th scope="col">Route and goods</th><th scope="col">What is next</th><th scope="col">Vendors</th><th scope="col" className="!text-right">Price</th><th scope="col" className="!pl-8">Due</th></tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} data-link onClick={(e) => { if (!(e.target as HTMLElement).closest("a, button")) navigate(`/quotes/${row.id}`); }} className={cn("[&>td]:!h-[68px]", !isActive(row) && "text-muted")}>
              <td>
                <Link to={`/quotes/${row.id}`} className="block truncate text-base font-semibold text-ink hover:underline">{customerOf(row)}</Link>
                <span className="flex items-center gap-1.5 text-muted"><Ref className="text-sm font-medium">{row.ref}</Ref>{row.kind !== "freight" && <span>{QUOTE_KIND[row.kind]}</span>}</span>
              </td>
              <td>
                <span className="flex"><RowRoute row={row} /></span>
                <span className="block truncate text-muted">{row.goods || "Goods not known yet"}</span>
              </td>
              <td>
                {isActive(row) && <StepText step={nextStep(row)} className="mb-1" />}
                <Tag tone={QUOTE_STAGE[row.stage].tone} className="h-5">{QUOTE_STAGE[row.stage].label}</Tag>
              </td>
              <td>
                <span className="num block truncate">{answered(row)}</span>
                <BestOffer row={row} base={base} />
              </td>
              <td className="text-right">
                {row.sell_total != null ? <><span className="num block truncate font-medium text-ink">{fmtMoney(row.sell_total, row.sell_currency)}</span><MarginText sell={row.sell_total} cost={row.cost_total} /></> : <span className="text-muted">Not priced</span>}
              </td>
              <td className="!pl-8">
                <span className="flex items-center justify-between gap-2">
                  {isActive(row) && row.due_at ? <Deadline at={row.due_at} /> : <span />}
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
            <Link to={`/quotes/${row.id}`} className="block py-3.5 active:bg-sunken">
              <span className="flex items-center justify-between gap-3">
                <span className="truncate text-md font-medium">{customerOf(row)}</span>
                {isActive(row) && <Deadline at={row.due_at} />}
              </span>
              <span className="mt-0.5 flex text-sm"><RowRoute row={row} /></span>
              {isActive(row) && <StepText step={nextStep(row)} className="mt-1.5" />}
              <span className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">
                <Ref className="text-sm font-medium">{row.ref}</Ref>
                <Tag tone={QUOTE_STAGE[row.stage].tone} className="h-5">{QUOTE_STAGE[row.stage].label}</Tag>
                {row.sell_total != null ? <span className="num text-ink">{fmtMoney(row.sell_total, row.sell_currency)}</span> : <BestOffer row={row} base={base} />}
                <MarginText sell={row.sell_total} cost={row.cost_total} />
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
