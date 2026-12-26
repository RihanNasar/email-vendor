/** Apart from the rest, because the customer's own page shows them too and has to stay light. */
import type { ReactNode } from "react";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { fmtMoney } from "@/lib/format";

export function Lines({ bill }: { bill: Pick<S["CustomerInvoiceOut"], "lines" | "currency" | "subtotal" | "tax_pct" | "tax_amount" | "tax_label" | "total"> }) {
  const money = (n: number) => fmtMoney(n, bill.currency, { cents: true });
  const sum = (label: ReactNode, value: number, strong = false) => <tr className={cn(strong && "font-head text-xl")}><th scope="row" className="pt-2.5 text-left font-normal">{label}</th><td className="num whitespace-nowrap pt-2.5 text-right">{money(value)}</td></tr>;
  return (
    <table className="w-full border-collapse" aria-label="Charges">
      <tbody>{bill.lines.map((l, i) => <tr key={i} className="border-b border-line"><th scope="row" className="break-words py-2.5 pr-4 text-left font-normal">{l.label}</th><td className="num whitespace-nowrap py-2.5 text-right">{money(l.amount)}</td></tr>)}</tbody>
      <tfoot>{bill.tax_pct > 0 && <>{sum("Subtotal", bill.subtotal)}{sum(`${bill.tax_label} ${bill.tax_pct}%`, bill.tax_amount)}</>}{sum("Total", bill.total, true)}</tfoot>
    </table>
  );
}

export function Profit({ profit: p }: { profit: S["JobProfit"] }) {
  return <p className="text-sm text-muted">This job {p.profit < 0 ? "loses" : "brings in"} <span className={cn("num font-medium", p.profit < 0 ? "text-over" : "text-ink")}>{fmtMoney(Math.abs(p.profit), p.currency)}</span>: {fmtMoney(p.billed, p.currency)} without tax, less {fmtMoney(p.cost, p.currency)} {p.expected ? "agreed with the vendor, who has not sent a bill yet" : "billed by vendors"}. Only your team sees this.</p>;
}
