import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { fmtMoney } from "@/lib/format";
import { rateHref, rateText } from "@/features/rates/link";
import { compareLines, type CompareRow, type LineState } from "./compare";

const NOTE: Record<LineState, string> = { ok: "As agreed", over: "Over", new: "Not agreed", less: "Under", unbilled: "Not billed", unknown: "Not matched" };
const n = (value: number | null) => (value == null ? "" : value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
const note = (row: CompareRow) => (row.state === "over" && row.agreed != null && row.billed != null && row.billed > row.agreed ? `+${n(row.billed - row.agreed)}` : NOTE[row.state]);

/** What was agreed beside what was billed, line by line. */
export function CompareTable({ invoice }: { invoice: S["InvoiceOut"] }) {
  if (!invoice.expected_lines.length)
    return (
      <Table head={["Charge", `Billed, ${invoice.currency}`]} cols="grid-cols-[minmax(0,1fr)_auto]">
        {invoice.lines.map((line, i) => <Row key={i}><Cell>{line.label}</Cell><Num>{n(line.amount)}</Num></Row>)}
        <Row total><Cell>Total</Cell><Num>{fmtMoney(invoice.total, invoice.currency, { cents: true })}</Num></Row>
      </Table>
    );

  const over = invoice.overcharge ?? 0;
  const agreedTotal = invoice.expected_lines.reduce((sum, l) => sum + l.amount, 0);
  return (
    <Table head={["Charge", "Agreed", "Billed", "Difference"]} cols="grid-cols-[minmax(0,1fr)_76px_76px] sm:grid-cols-[minmax(0,1fr)_92px_92px_84px]">
      {compareLines(invoice).map((row, i) => {
        const bad = row.state === "over" || row.state === "new";
        return (
          <Row key={i} className={cn(row.state === "unbilled" && "text-muted")}>
            <Cell>
              <span className={cn("block break-words", bad && "font-medium")}>{row.label}</span>
              {row.agreedAs && <span className="block text-xs text-muted">Agreed as {row.agreedAs}</span>}
              {row.state !== "ok" && <span className={cn("num block text-xs sm:hidden", bad ? "font-medium text-over" : "text-muted")}>{note(row)}</span>}
            </Cell>
            <Num>{row.ref && row.agreed != null ? <Link to={rateHref(row.ref)} title={rateText(row.ref)} className="link">{n(row.agreed)}</Link> : n(row.agreed) || <span className="text-muted">None</span>}</Num>
            <Num className={cn(bad && "font-semibold text-over")}>{n(row.billed) || <span className="text-muted">None</span>}</Num>
            <Num className={cn("max-sm:hidden text-xs", bad ? "font-medium text-over" : "text-muted")}>{note(row)}</Num>
          </Row>
        );
      })}
      <Row total>
        <Cell>Total in {invoice.currency}</Cell>
        <Num>{n(agreedTotal)}</Num>
        <Num className={over > 0 ? "text-over" : ""}>{n(invoice.total)}</Num>
        <Num className="max-sm:hidden text-xs">{/* Agreed charges that are not billed yet make the plain subtraction misleading, so it is left out. */}
          {over > 0 && Math.abs(invoice.total - agreedTotal - over) < 0.01 && <span className="text-over">+{n(over)}</span>}</Num>
      </Row>
    </Table>
  );
}

function Table({ head, cols, children }: { head: string[]; cols: string; children: ReactNode }) {
  return (
    <div role="table" aria-label="Charges" className={cn("grid sheet overflow-hidden", cols)}>
      <div role="row" className={ROW + " border-b border-line text-sm text-muted"}>
        {head.map((h, i) => <span key={h} role="columnheader" className={cn(i > 0 && "text-right", i === 3 && "max-sm:hidden")}>{h}</span>)}
      </div>
      {children}
    </div>
  );
}

const ROW = "col-span-full grid grid-cols-subgrid items-baseline gap-x-3 py-3";
const Row = ({ children, className, total }: { children: ReactNode; className?: string; total?: boolean }) => (
  <div role="row" className={cn(ROW, "border-b border-line last:border-b-0", total && "font-medium", className)}>{children}</div>
);
const Cell = ({ children }: { children: ReactNode }) => <span role="cell" className="min-w-0">{children}</span>;
const Num = ({ children, className }: { children: ReactNode; className?: string }) => <span role="cell" className={cn("num text-right", className)}>{children}</span>;
