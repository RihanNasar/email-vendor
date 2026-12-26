import { Link, useNavigate } from "react-router-dom";
import { Lock, Plus } from "lucide-react";
import type { S } from "@/api/client";
import { useCan } from "@/api/hooks";
import { BILL_STATUS } from "@/features/receivables/bill";
import { useMakeBill } from "@/features/receivables/data";
import { Profit } from "@/features/receivables/lines";
import { cn } from "@/lib/cn";
import { fmtDate, fmtMoney } from "@/lib/format";
import { INVOICE_STATUS } from "@/lib/labels";
import { Button, buttonClass, Panel, Tag, Tooltip } from "@/ui";

/** What we agreed to pay, what we have been billed, and what is left of the price we charged. */
export function MoneyPanel({ shipment: s, canEdit }: { shipment: S["ShipmentOut"]; canEdit: boolean }) {
  const money = (n?: number | null) => fmtMoney(n, s.currency);
  const cost = s.cost_total;
  const margin = s.sell_total != null && cost != null ? s.sell_total - cost : null;
  const pct = margin != null && s.sell_total ? Math.round((margin / s.sell_total) * 1000) / 10 : null;
  const overBilled = s.billed_total != null && cost != null && s.billed_total - cost > 0.005 ? s.billed_total - cost : 0;
  const nothing = cost == null && s.sell_total == null && !s.invoices.length;

  return (
    <Panel title="Money" actions={
      <Tooltip content="Customers and vendors never see these figures"><span tabIndex={0} className="inline-flex items-center gap-1.5 rounded-sm px-1 text-xs text-muted"><Lock className="size-3.5" aria-hidden />Your team only</span></Tooltip>
    }>
      {nothing && <p className="mb-3 text-muted">No agreed cost yet. It comes from the vendor's offer when a quote is won.</p>}
      <div className={cn("grid gap-x-10 gap-y-5", !nothing && "md:grid-cols-2")}>
        {(cost != null || s.cost_lines.length > 0) && (
          <div>
            <h3 className="mb-1 text-md">Agreed with {s.partner?.company ?? "the vendor"}</h3>
            <dl>
              {s.cost_lines.map((line, i) => <Row key={i} label={line.label} value={money(line.amount)} />)}
              <Row label="Agreed total" value={money(cost)} strong />
            </dl>
          </div>
        )}
        {!nothing && (
          <div>
            <h3 className="mb-1 text-md">How it stands</h3>
            <dl>
              <Row label="Customer pays" value={money(s.sell_total) || "Not priced"} />
              <Row label="Agreed cost" value={money(cost) || "Not agreed"} />
              {margin != null && <Row label={<>Margin{pct != null && <span className="num text-muted"> {pct}%</span>}</>} value={money(margin)} strong tone={margin < 0 ? "text-over" : undefined} />}
              <Row label="Billed so far" value={s.billed_total != null ? money(s.billed_total) : s.invoices.length ? "No exchange rate" : "Nothing yet"} />
              {overBilled > 0 && <Row label="Over the agreed cost" value={money(overBilled)} tone="text-over" />}
            </dl>
          </div>
        )}
      </div>
      <CustomerSide shipment={s} />
      <div className="mt-5">
        <div className="flex items-center justify-between border-b border-line pb-1.5">
          <h3 className="text-md">Vendor invoices</h3>
          {canEdit && <Link to={`/invoices?new=1&shipment=${s.id}${s.partner ? `&vendor=${s.partner.id}` : ""}`} className={buttonClass("ghost", "sm")}><Plus className="size-4" aria-hidden />Add invoice</Link>}
        </div>
        {s.invoices.length === 0 ? <p className="pt-2.5 text-sm text-muted">None received yet. Each one is checked against the agreed cost.</p> : (
          <ul className="divide-y divide-line">
            {s.invoices.map((inv) => (
              <li key={inv.id}>
                <Link to={`/invoices/${inv.id}`} className="-mx-2 flex flex-wrap items-center gap-x-3 gap-y-1 rounded px-2 py-2.5 hover:bg-sunken">
                  <span className="font-ref text-[12.5px] text-action">{inv.number}</span>
                  <span className="min-w-0 flex-1 truncate text-sm text-muted">{inv.partner.company}{inv.due_on && inv.status !== "paid" ? `, due ${fmtDate(inv.due_on)}` : ""}</span>
                  {inv.findings.length > 0 && inv.status !== "paid" && <span className="num text-sm font-medium text-over">{inv.overcharge && inv.overcharge > 0 ? `${fmtMoney(inv.overcharge, inv.currency)} over` : "Needs a look"}</span>}
                  <span className="num font-medium">{fmtMoney(inv.total, inv.currency)}</span>
                  <Tag tone={INVOICE_STATUS[inv.status].tone}>{INVOICE_STATUS[inv.status].label}</Tag>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Panel>
  );
}

function CustomerSide({ shipment: s }: { shipment: S["ShipmentOut"] }) {
  const may = useCan("invoices"), navigate = useNavigate();
  const make = useMakeBill((bill) => navigate(`/invoices/customers/${bill.id}`));
  return (
    <div className="mt-5">
      <div className="flex items-center justify-between border-b border-line pb-1.5">
        <h3 className="text-md">Invoices to the customer</h3>
        {may && s.status !== "cancelled" && <Button size="sm" variant="ghost" icon={<Plus className="size-4" />} loading={make.isPending} onClick={() => make.mutate({ shipment_id: s.id })}>{s.customer_invoices.some((i) => i.status === "draft") ? "Open the draft" : "Make one"}</Button>}
      </div>
      {s.customer_invoices.length === 0 ? <p className="pt-2.5 text-sm text-muted">None yet. One is prepared by itself when the job is delivered.</p> : (
        <ul className="divide-y divide-line">{s.customer_invoices.map((i) => (
          <li key={i.id}><Link to={`/invoices/customers/${i.id}`} className="-mx-2 flex flex-wrap items-center gap-x-3 gap-y-1 rounded px-2 py-2.5 hover:bg-sunken">
            <span className="font-ref text-[12.5px] text-action">{i.number ?? "Draft"}</span>
            <span className="min-w-0 flex-1 truncate text-sm text-muted">{i.who}{i.status === "open" && i.due_on ? `, due ${fmtDate(i.due_on)}` : ""}</span>
            <span className="num font-medium">{fmtMoney(i.total, i.currency)}</span>
            <Tag tone={i.overdue ? "over" : BILL_STATUS[i.status].tone}>{i.overdue ? "Late" : BILL_STATUS[i.status].label}</Tag>
          </Link></li>
        ))}</ul>
      )}
      {s.profit && <div className="mt-3"><Profit profit={s.profit} /></div>}
    </div>
  );
}

const Row = ({ label, value, strong, tone }: { label: React.ReactNode; value: string; strong?: boolean; tone?: string }) => (
  <div className={cn("flex items-baseline justify-between gap-4 py-1.5", strong && "mt-1 border-t border-line pt-2 font-medium", tone)}>
    <dt className="min-w-0">{label}</dt>
    <dd className="num whitespace-nowrap">{value}</dd>
  </div>
);
