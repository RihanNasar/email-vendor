import { TriangleAlert } from "lucide-react";
import { cn } from "@/lib/cn";
import { fmtMoney } from "@/lib/format";
import { fmtRate, marginOf } from "./money";

/** What we keep. Margin and markup are both shown, by name, because mixing them up is how quotes lose money. */
export function MarginPanel({ sell, cost, currency, unknown }: { sell: number | null; cost: number | null; currency: string; unknown?: string }) {
  const m = marginOf(sell, cost);
  if (!m) return <div className="rounded-sm bg-sunken p-3 text-sm text-muted">{unknown ?? "There is no vendor cost on this price, so the margin is not known."}</div>;
  const warn = m.level !== "ok";
  return (
    <div role="status" className={cn("rounded-sm p-3", { ok: "bg-sunken", thin: "bg-flag-soft", loss: "bg-over-soft" }[m.level])}>
      <p className="flex items-baseline justify-between gap-3 text-sm text-muted">Vendor cost<span className="num text-ink">{fmtMoney(cost, currency)}</span></p>
      <p className="mt-1 flex items-baseline justify-between gap-3 text-sm text-muted">{m.amount < 0 ? "You lose" : "You keep"}<span className={cn("num font-head text-2xl font-semibold leading-none", m.level === "loss" ? "text-over" : "text-ink")}>{fmtMoney(Math.abs(m.amount), currency)}</span></p>
      <p className="mt-2 grid grid-cols-2 gap-2 border-t border-ink/10 pt-2 text-sm text-muted">
        <span>Margin <span className="num block text-md font-medium text-ink">{fmtRate(m.marginPct) || "None"}</span><span className="text-xs">of your price</span></span>
        <span>Markup <span className="num block text-md font-medium text-ink">{fmtRate(m.markupPct) || "None"}</span><span className="text-xs">on top of cost</span></span>
      </p>
      {warn && <p className={cn("mt-2 flex items-start gap-1.5 text-sm font-medium", m.level === "loss" ? "text-over" : "text-flag-text")}><TriangleAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden />{m.level === "loss" ? "This price is below what the vendor charges." : "Under 5% margin. One surprise charge and it is gone."}</p>}
    </div>
  );
}
