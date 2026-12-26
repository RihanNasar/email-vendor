import { Link } from "react-router-dom";
import { Receipt } from "lucide-react";
import { fmtMoney, plural } from "@/lib/format";
import { Empty } from "@/ui";
import type { Overcharges } from "./data";

/** Beside the list until an invoice is chosen: who bills more than they agreed. */
export function Summary({ data }: { data?: Overcharges }) {
  if (!data) return null;
  if (!data.count && !data.unknown) return <Empty className="px-6 md:px-10 lg:!grid-cols-1 lg:max-w-2xl" icon={<Receipt />} title="Every bill, line by line" example={[["Ocean freight", "Agreed 3,680", "Same", "3,680"], ["Bunker", "Agreed 420", "Same", "420"], ["Congestion surcharge", "Agreed 200", "200 too much", "400"]]}>Each one is laid out next to what was agreed, so any difference is easy to see.</Empty>;
  const most = data.vendors[0]?.amount || 1;
  return (
    <div className="max-w-2xl p-6 lg:p-8">
      <p className="text-muted">Billed over the agreed rates</p>
      <p className="num font-head text-4xl text-over">{fmtMoney(Math.round(data.total), data.currency)}</p>
      <p className="mt-1 text-muted">
        Found on {plural(data.count, "invoice")}.{data.unknown > 0 && ` ${plural(data.unknown, "more invoice")} could not be added up, because there is no exchange rate for the currency.`}
      </p>
      <h2 className="mb-3 mt-8 border-b border-line pb-1.5 text-lg">By vendor</h2>
      <ul className="space-y-3.5">
        {data.vendors.slice(0, 8).map((v) => (
          <li key={v.id}>
            <span className="flex items-baseline justify-between gap-4">
              <Link to={`/vendors/${v.id}`} className="min-w-0 truncate font-medium hover:underline">{v.name}</Link>
              <span className="num shrink-0">{fmtMoney(Math.round(v.amount), data.currency)} <span className="text-sm text-muted">on {v.count}</span></span>
            </span>
            <span aria-hidden className="mt-1 block h-1.5 bg-ink/[0.07]"><span className="block h-full bg-over" style={{ width: `${Math.max(2, (v.amount / most) * 100)}%` }} /></span>
          </li>
        ))}
      </ul>
      <p className="mt-8 text-sm text-muted">Choose an invoice to see it line by line.</p>
    </div>
  );
}
