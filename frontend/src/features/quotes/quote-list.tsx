import { Link, useNavigate } from "react-router-dom";
import type { S } from "@/api/client";
import { showAddress } from "@/lib/address";
import { cn } from "@/lib/cn";
import { fmtMoney } from "@/lib/format";
import { QUOTE_STAGE } from "@/lib/labels";
import { Deadline, Route, Tag, TrustBox } from "@/ui";
import { fmtRate, marginOf } from "./money";
import { nextStep, type NextStep } from "./next-step";

type Row = S["QuoteRow"];

export const customerOf = (row: Pick<Row, "customer" | "contact_name" | "contact_email">) => row.customer?.name ?? row.contact_name ?? (row.contact_email && showAddress(row.contact_email)) ?? "No customer yet";

/** The one line that says what to do. Yellow only when it is ours to do. */
export function StepText({ step, className, wrap }: { step: NextStep; className?: string; wrap?: boolean }) {
  return (
    <span className={cn("flex min-w-0 items-center gap-2 text-sm", step.kind !== "act" && "text-muted", className)}>
      {step.kind === "act" && <span className="size-1.5 shrink-0 rounded-full bg-flag" role="img" aria-label="Needs us" />}
      <span className={wrap ? undefined : "truncate"}>{step.text}</span>
    </span>
  );
}

export function answered(row: Pick<Row, "asked_count" | "offer_count">): string {
  if (row.asked_count) return `${Math.min(row.offer_count, row.asked_count)} of ${row.asked_count} answered`;
  return row.offer_count ? `${row.offer_count} without asking` : "None asked";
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
      <table className="data-table hidden table-fixed md:table [&_td]:!h-[84px]">
        <colgroup><col className="w-[36%]" /><col className="w-[34%]" /><col className="w-[17%]" /><col className="w-[13%]" /></colgroup>
        <thead><tr><th scope="col">Quote</th><th scope="col">Next</th><th scope="col" className="!text-right">Price</th><th scope="col" className="!text-right">Due</th></tr></thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} data-link onClick={(e) => { if (!(e.target as HTMLElement).closest("a, button")) navigate(`/quotes/${row.id}`); }}>
              <td>
                <Link to={`/quotes/${row.id}`} className="block truncate text-md font-medium hover:underline">{customerOf(row)}</Link>
                <span className="flex min-w-0 text-sm text-muted"><RowRoute row={row} /></span>
              </td>
              <td>{isActive(row) ? <StepText step={nextStep(row)} className="text-base" /> : <Tag tone={QUOTE_STAGE[row.stage].tone}>{QUOTE_STAGE[row.stage].label}</Tag>}</td>
              <td className="num text-right">{row.sell_total != null ? fmtMoney(row.sell_total, row.sell_currency) : <BestOffer row={row} base={base} />}</td>
              <td className="text-right">{isActive(row) && row.due_at && <Deadline at={row.due_at} />}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <ul className="divide-y divide-line md:hidden">
        {rows.map((row) => (
          <li key={row.id}>
            <Link to={`/quotes/${row.id}`} className="block py-4">
              <span className="flex items-baseline justify-between gap-3"><span className="truncate text-md font-medium">{customerOf(row)}</span>{isActive(row) && <Deadline at={row.due_at} />}</span>
              <span className="mt-0.5 flex text-sm text-muted"><RowRoute row={row} /></span>
              <span className="mt-2 flex items-baseline justify-between gap-3">
                {isActive(row) ? <StepText step={nextStep(row)} /> : <Tag tone={QUOTE_STAGE[row.stage].tone}>{QUOTE_STAGE[row.stage].label}</Tag>}
                {row.sell_total != null && <span className="num shrink-0 text-sm">{fmtMoney(row.sell_total, row.sell_currency)}</span>}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
