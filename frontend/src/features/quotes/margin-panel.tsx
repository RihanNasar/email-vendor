import { TriangleAlert } from "lucide-react";
import { cn } from "@/lib/cn";
import { fmtMoney } from "@/lib/format";
import { fmtRate, marginOf } from "./money";

/** What we keep. Margin and markup are both shown, by name, because mixing them up is how quotes lose money. */
export function MarginPanel({ sell, cost, currency, unknown }: { sell: number | null; cost: number | null; currency: string; unknown?: string }) {
  const m = marginOf(sell, cost);
  if (!m) return <div className="text-sm text-muted">{unknown ?? "There is no vendor cost on this price, so the margin is not known."}</div>;
  const warn = m.level !== "ok";
  return (
    <div role="status" className={cn("rounded-md", m.level !== "ok" && "p-4", { ok: "lg:pl-4", thin: "bg-flag-soft", loss: "bg-over-soft" }[m.level])}>
      <p className="text-sm text-muted">{m.amount < 0 ? "You lose" : "You keep"}</p>
      <p className={cn("num font-head text-2xl", m.level === "loss" ? "text-over" : "text-ink")}>{fmtMoney(Math.abs(m.amount), currency)}</p>
      <p className="num mt-2 text-sm text-muted">Margin {fmtRate(m.marginPct) || "none"}, markup {fmtRate(m.markupPct) || "none"}</p>
      <p className="num text-sm text-muted">Vendor cost {fmtMoney(cost, currency)}</p>
      {warn && <p className={cn("mt-2 flex items-start gap-1.5 text-sm font-medium", m.level === "loss" ? "text-over" : "text-flag-text")}><TriangleAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden />{m.level === "loss" ? "This price is below what the vendor charges." : "Under 5% margin. One surprise charge and it is gone."}</p>}
    </div>
  );
}
