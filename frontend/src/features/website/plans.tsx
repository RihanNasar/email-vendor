import { useQuery } from "@tanstack/react-query";
import { call, client, type S } from "@/api/client";
import { cn } from "@/lib/cn";
import { fmtMoney } from "@/lib/format";
import { Segmented } from "@/ui";

export type Interval = "month" | "year";

export const usePlans = () => useQuery({ queryKey: ["public-plans"], queryFn: () => call(client.GET("/api/v1/public/plans")), staleTime: 300_000 });

export const IntervalPick = ({ value, onChange }: { value: Interval; onChange: (v: Interval) => void }) => (
  <Segmented label="Pay by" value={value} onChange={onChange} options={[{ value: "month", label: "Monthly" }, { value: "year", label: "Yearly" }]} />
);

/** Months you do not pay for by taking a year. Worked out, so it is never a promise the price does not keep. */
export const freeMonths = (p: S["PlanOut"]) => Math.floor((p.month * 12 - p.year) / p.month);

/** One plan. The same on the website and in Settings, so nobody meets another price after signing up. */
export function PlanCard({ plan: p, interval, currency, children, lifted, mark }: { plan: S["PlanOut"]; interval: Interval; currency: string; children: React.ReactNode; lifted?: boolean; mark?: React.ReactNode }) {
  const price = interval === "month" ? p.month : p.year / 12;
  return (
    <section aria-label={p.name} className={cn("flex flex-col rounded-lg p-7 md:p-9", lifted ? "bg-panel shadow-relief" : "border border-line")}>
      <div className="flex items-baseline justify-between gap-3"><h3 className="text-xl">{p.name}</h3>{mark}</div>
      <p className="mt-1.5 text-muted md:min-h-12">{p.about}</p>
      <p className="mt-6 flex items-baseline gap-2"><span className="num font-head text-3xl">{fmtMoney(Math.round(price), currency, { cents: false })}</span><span className="text-muted">a month</span></p>
      <p className="text-sm text-muted">{interval === "year" ? `${fmtMoney(p.year, currency, { cents: false })} billed once a year` : "Billed monthly, stop whenever you like"}</p>
      <div className="mt-7">{children}</div>
      <ul className="mt-7 space-y-2.5 border-t border-line pt-6">
        <li>{p.people ? `Up to ${p.people} people, and any number who only look` : "Any number of people"}</li>
        {p.points.map((x) => <li key={x}>{x}</li>)}
      </ul>
    </section>
  );
}
