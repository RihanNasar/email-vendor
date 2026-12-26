/** Each section is a question the owner asks, the answer in figures and words, and the evidence beside it. */
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import type { S } from "@/api/client";
import { useMe } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { fmtDate, fmtHours, fmtMoney, fmtNumber, fmtPct, plural } from "@/lib/format";
import { FunnelChart, MoneySplit, PALE, RankedBars, SpeedChart } from "./charts";
import { buckets } from "./weekly";

type Props = { report: S["ReportOut"] };
type Weekly = S["ReportOut"]["weekly"];

const span = (days: number) => (days === 365 ? "the last year" : `the last ${days} days`);
const whole = (r: S["ReportOut"], n: number) => fmtMoney(n, r.base_currency, { cents: false });
const SECTION = "border-b border-line py-6 last:border-b-0 md:py-7";

function Question({ ask, answer, children, evidence }: { ask: string; answer: ReactNode; children?: ReactNode; evidence?: ReactNode }) {
  return (
    <section className={cn(SECTION, "grid gap-x-10 gap-y-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]")}>
      <div className={cn("min-w-0", !evidence && "lg:col-span-2")}>
        <h2 className="text-xl">{ask}</h2>
        <p className="mt-1 font-head text-3xl">{answer}</p>
        {children && <div className="mt-2 max-w-prose space-y-2 text-muted [&_strong]:font-semibold [&_strong]:text-ink">{children}</div>}
      </div>
      {evidence && <div className="min-w-0">{evidence}</div>}
    </section>
  );
}

const Quiet = ({ children }: { children: ReactNode }) => <p className="flex min-h-24 items-center rounded-md bg-sunken px-5 py-4 text-sm text-muted">{children}</p>;

function trendWords(timed: Weekly): string {
  if (timed.length < 4) return "";
  const half = Math.floor(timed.length / 2);
  const mean = (w: Weekly) => w.reduce((sum, x) => sum + x.median_quote_hours!, 0) / w.length;
  const change = Math.round((mean(timed.slice(-half)) / mean(timed.slice(0, half)) - 1) * 100);
  if (!Number.isFinite(change)) return "";
  if (Math.abs(change) < 10) return "The pace has been steady.";
  return change < 0 ? `The second half was ${-change}% quicker than the first.` : `The second half was ${change}% slower than the first.`;
}

export function Speed({ report: r }: Props) {
  const timed = r.weekly.filter((w) => w.median_quote_hours != null);
  const [first, last] = [timed[0], timed.at(-1)];
  return (
    <Question ask="How fast do you quote?" answer={r.median_quote_hours == null ? "Not known yet" : fmtHours(r.median_quote_hours)}
      evidence={first && last && first !== last
        ? <SpeedChart weekly={r.weekly} summary={`${fmtHours(first.median_quote_hours)} in the week of ${fmtDate(first.week)}, ${fmtHours(last.median_quote_hours)} in the week of ${fmtDate(last.week)}. Every value is in the table at the end of the page.`} />
        : <Quiet>A trend needs quotes from at least two different weeks. {first ? "There is one so far." : "There are none so far."}</Quiet>}>
      {r.median_quote_hours == null ? <p>No quotes were sent in {span(r.days)}.</p> : <p>Half of your quotes in {span(r.days)} went out faster than this, half slower. {trendWords(timed)}</p>}
    </Question>
  );
}

export function Wins({ report: r }: Props) {
  const decided = r.won + r.lost;
  const unquoted = r.requests - r.quoted;
  const reasons = r.lost_reasons.map((x) => ({ name: x.name || "No reason given", value: x.count || x.value }));
  return (
    <Question ask="How much do you win?" answer={r.win_rate_pct == null ? "Nothing decided yet" : `${fmtPct(r.win_rate_pct)} of decided quotes`}
      evidence={r.requests ? <FunnelChart data={buckets(r.weekly)} summary={`${plural(r.requests, "request")}, ${r.quoted} quoted and ${r.won} won in ${span(r.days)}. Every week is in the table at the end of the page.`} /> : <Quiet>No requests came in during this period.</Quiet>}>
      <p><strong className="num">{plural(r.requests, "request")}</strong> came in, <strong className="num">{r.quoted}</strong> got a quote and <strong className="num">{r.won}</strong> said yes.{unquoted > 0 && ` ${unquoted} ${unquoted === 1 ? "has" : "have"} no quote yet.`}</p>
      {decided > 0 && decided < 5 && <p>Only {decided} decided so far, so the percentage will jump around.</p>}
      {reasons.length > 0 ? <RankedBars className="!mt-5 max-w-sm text-ink" title={r.lost === 1 ? "Why one was lost" : `Why ${r.lost} were lost`} rows={reasons.slice(0, 5).map((x) => ({ ...x, text: fmtNumber(x.value) }))} />
        : r.lost > 0 && <p>{plural(r.lost, "quote")} lost, with no reasons written down. Give one when you close a quote and it shows here.</p>}
    </Question>
  );
}

function Figure({ label, value, swatch, over }: { label: string; value: string; swatch?: string; over?: boolean }) {
  return (
    <div className="min-w-0">
      <dt className="flex items-center gap-1.5 text-sm text-muted">{swatch && <span aria-hidden className="size-2.5 shrink-0 rounded-[2px]" style={{ background: swatch }} />}{label}</dt>
      <dd className={cn("font-head text-xl sm:text-2xl", over && "text-over")}>{value}</dd>
    </div>
  );
}

export function Earnings({ report: r }: Props) {
  if (!r.revenue) return <Question ask="What do you earn?" answer="No won quotes yet"><p>Revenue, cost and margin show here after the first win in this period.</p></Question>;
  return (
    <Question ask="What do you earn?" answer={whole(r, r.margin)}
      evidence={
        <div>
          <dl className="grid grid-cols-3 gap-4">
            <Figure label="Customers pay" value={whole(r, r.revenue)} />
            <Figure label="Vendors cost" value={whole(r, r.cost)} swatch={PALE} />
            <Figure label="You keep" value={whole(r, r.margin)} swatch="rgb(var(--transit))" over={r.margin < 0} />
          </dl>
          <MoneySplit cost={r.cost} margin={r.margin} />
        </div>
      }>
      <p>{r.margin < 0 ? "A loss" : "Margin"} on quotes won in {span(r.days)}{r.margin_pct != null && <>, <strong className="num">{fmtPct(r.margin_pct)}</strong> of what customers pay</>}. Other currencies are converted with <Link to="/settings/company" className="link">your exchange rates</Link>.</p>
    </Question>
  );
}

export function Origins({ report: r }: Props) {
  if (!r.top_customers.length && !r.top_lanes.length) return null;
  const rows = (list: S["NameValue"][]) => list.slice(0, 6).map((x) => ({ name: x.name, value: x.value, text: whole(r, x.value), note: x.count ? plural(x.count, "win") : undefined }));
  return (
    <section className={SECTION}>
      <h2 className="text-xl">Where does the business come from?</h2>
      <div className="mt-4 grid gap-x-10 gap-y-8 md:grid-cols-2">
        {r.top_customers.length > 0 && <RankedBars title="Customers, by revenue" rows={rows(r.top_customers)} />}
        {r.top_lanes.length > 0 && <RankedBars title="Lanes, by revenue" rows={rows(r.top_lanes)} />}
      </div>
    </section>
  );
}

function Watch({ value, title, none, link, action, over, children }: { value: string | null; title: string; none: string; link: string; action: string; over?: boolean; children: ReactNode }) {
  return (
    <div>
      <p className="font-head text-2xl">{value ? <><span className={cn(over && "text-over")}>{value}</span> {title}</> : none}</p>
      <p className="mt-1 text-muted">{children} {value && <Link to={link} className="whitespace-nowrap link">{action}</Link>}</p>
    </div>
  );
}

export function Savings({ report: r }: Props) {
  return (
    <section className={SECTION}>
      <h2 className="text-xl">What money is being protected?</h2>
      <div className="mt-3 grid gap-x-10 gap-y-6 md:grid-cols-2">
        <Watch value={r.owed.open ? whole(r, r.owed.open) : null} title="customers still owe you" none="Customers owe you nothing" link="/invoices/customers?show=open" action="See invoices">{r.owed.overdue_count > 0 ? <>{plural(r.owed.overdue_count, "invoice")} late, {whole(r, r.owed.overdue)} in all{r.owed.over_30 > 0 && <>, of which {whole(r, r.owed.over_30)} for over 30 days</>}.</> : "Nothing is late."}</Watch>
        <Watch value={r.overcharges_found ? whole(r, r.overcharges_found) : null} title="overcharged by vendors" none="No overcharges found" link="/invoices" action="See invoices">Found by checking each bill against the offer you accepted.</Watch>
        <Watch value={r.demurrage_exposure ? whole(r, r.demurrage_exposure) : null} title="in demurrage building up" none="No demurrage building up" link="/shipments?view=attention" action="See shipments" over>From containers kept past their free time.</Watch>
      </div>
    </section>
  );
}

const usd = (n: number) => (n > 0 && n < 0.01 ? "under USD 0.01" : fmtMoney(n, "USD", { cents: true }));
const words = (name: string) => { const text = name.replace(/_/g, " "); return text.charAt(0).toUpperCase() + text.slice(1); };

export function AiCost({ report: r }: Props) {
  const enabled = useMe().data?.ai_enabled;
  if (!r.ai_calls) return <Question ask="What does AI cost?" answer="Nothing"><p>{enabled ? "AI was not used in this period." : "AI is not connected. Fixed rules read your mail instead."}</p></Question>;
  // When the model has no known price, calls are counted but their cost comes back as zero.
  const known = r.ai_cost_usd > 0;
  const rows = r.ai_by_operation.slice(0, 6).map((x) => known
    ? { name: words(x.name), value: x.value, text: x.value ? usd(x.value) : "Price not known", note: plural(x.count, "call") }
    : { name: words(x.name), value: x.count, text: fmtNumber(x.count) });
  return (
    <Question ask="What does AI cost?" answer={known ? usd(r.ai_cost_usd) : "Price not known"} evidence={rows.length > 0 && <RankedBars title={known ? "Cost, by job" : "Calls, by job"} rows={rows} />}>
      {known ? <p>For <strong className="num">{fmtNumber(r.ai_calls)}</strong> {r.ai_calls === 1 ? "call" : "calls"}{r.requests > 0 && <>, {usd(r.ai_cost_usd / r.requests)} for each request you received</>}.</p>
        : <p>AI was used <strong className="num">{fmtNumber(r.ai_calls)}</strong> {r.ai_calls === 1 ? "time" : "times"}, with a model we have no price for. Check your provider's bill.</p>}
    </Question>
  );
}

export function WeeklyTable({ report: r }: Props) {
  if (!r.weekly.length) return null;
  const right = "!text-right";
  return (
    <details className="group">
      <summary className="flex cursor-pointer list-none items-center gap-1.5 py-4 link focus-visible:ring-inset focus-visible:ring-offset-0 [&::-webkit-details-marker]:hidden"><ChevronRight className="size-4 transition-transform group-open:rotate-90" aria-hidden />Show every week as a table</summary>
      <div className="scroll-thin overflow-x-auto border-t border-line ">
        <table className="data-table">
          <thead><tr><th scope="col">Week of</th><th scope="col" className={right}>Requests</th><th scope="col" className={right}>Quoted</th><th scope="col" className={right}>Won</th><th scope="col" className={right}>Median to quote</th></tr></thead>
          <tbody className="num [&_td]:!h-9">
            {[...r.weekly].reverse().map((w) => <tr key={w.week}><td className="whitespace-nowrap">{fmtDate(w.week)}</td><td className="text-right">{w.requests}</td><td className="text-right">{w.quoted}</td><td className="text-right">{w.won}</td><td className="text-right">{fmtHours(w.median_quote_hours) || <span className="text-muted">–</span>}</td></tr>)}
          </tbody>
        </table>
      </div>
    </details>
  );
}
