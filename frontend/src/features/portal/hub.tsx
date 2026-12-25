import { useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, ChevronDown, Receipt, ShieldAlert } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { daysUntil, fmtDate, fmtHours, fmtMoney, fmtPct, plural } from "@/lib/format";
import { cn } from "@/lib/cn";
import { Button, buttonClass, Deadline, Tag, type Tone } from "@/ui";
import { HubInvoiceDialog } from "./hub-invoice";
import { JobCard } from "./hub-jobs";
import { PortalError, PortalLoading, PortalShell } from "./portal-shell";

type Hub = S["PublicHub"];

export function HubPortal() {
  const { token = "" } = useParams();
  const query = useQuery({
    queryKey: ["hub", token],
    queryFn: () => call(client.GET("/api/v1/public/hub/{token}", { params: { path: { token } } })),
    refetchInterval: 60_000,
  });
  if (query.isPending) return <PortalLoading title="Your page" />;
  if (query.isError && !query.data) return <PortalError error={query.error} retry={() => void query.refetch()} />;
  return <Page token={token} hub={query.data} />;
}

const finished = (job: S["PublicHubJob"]) => job.status === "cancelled" || job.status === "delivered";
const recent = (job: S["PublicHubJob"]) => {
  const done = job.milestones.filter((m) => m.done_at).at(-1)?.done_at;
  return job.status === "delivered" && done != null && daysUntil(done) >= -3;
};

function Page({ token, hub }: { token: string; hub: Hub }) {
  const qc = useQueryClient();
  const [invoicing, setInvoicing] = useState<{ job?: number } | null>(null);
  const onHub = (next: Hub) => qc.setQueryData(["hub", token], next);
  const open = hub.requests.filter((r) => !r.outcome && (r.status === "sent" || r.status === "viewed"));
  const waiting = hub.requests.filter((r) => !r.outcome && r.status === "answered");
  // A job stays up for a few days after delivery: that is when the proof of delivery and the invoice are sent.
  const jobs = hub.jobs.filter((j) => !finished(j) || recent(j));
  const past = hub.jobs.filter((j) => !jobs.includes(j));
  const unpaid = hub.invoices.filter((i) => i.status !== "paid").length;
  const summary = [
    open.length && `${plural(open.length, "request")} to answer`,
    `${plural(hub.jobs.filter((j) => !finished(j)).length, "job")} under way`,
    unpaid && `${plural(unpaid, "invoice")} not paid yet`,
  ].filter(Boolean).join(", ");

  return (
    <PortalShell company={hub.company} title={hub.partner_company} meta={summary}
      actions={<Button size="lg" icon={<Receipt className="size-4" />} onClick={() => setInvoicing({})}>Send an invoice</Button>}>
      <Expiry hub={hub} />
      <div className="grid items-start gap-x-6 gap-y-7 lg:grid-cols-[minmax(0,1fr)_360px]">
        <div className="min-w-0 space-y-7">
          {open.length > 0 && (
            <Section title="Requests to answer" count={open.length}>
              <ul className="divide-y divide-line rounded border border-line bg-panel">
                {open.map((r, i) => (
                  <li key={r.url} className="flex flex-wrap items-center gap-x-4 gap-y-3 p-4">
                    <div className="min-w-0 flex-1 basis-52">
                      <h3 className="text-xl leading-tight">{r.origin || r.destination ? `${r.origin ?? "?"} to ${r.destination ?? "?"}` : (r.commodity ?? r.ref)}</h3>
                      <p className="text-sm text-muted">{[r.commodity, r.ref].filter(Boolean).join(", ")}</p>
                      {r.respond_by && <p className="mt-0.5 text-sm">Answer by {fmtDate(r.respond_by)} <Deadline at={r.respond_by} className="ml-1" /></p>}
                    </div>
                    <Link to={localPath(r.url)} className={buttonClass(i === 0 ? "primary" : "secondary", "lg", "max-sm:w-full")}>Send your price<ArrowRight className="size-4" aria-hidden /></Link>
                  </li>
                ))}
              </ul>
            </Section>
          )}
          <Section title="Your jobs" count={jobs.length}>
            {jobs.length
              ? <div className="space-y-3">{jobs.map((j, i) => <JobCard lead={i === 0 && !open.length} key={j.shipment_id} token={token} job={j} broker={hub.clears_customs} onHub={onHub} onInvoice={() => setInvoicing({ job: j.shipment_id })} />)}</div>
              : <Quiet>No jobs under way. When a price of yours is chosen, the job appears here.</Quiet>}
          </Section>
          {waiting.length > 0 && (
            <Section title="Waiting for a decision" count={waiting.length}>
              <RequestList items={waiting} />
            </Section>
          )}
        </div>
        <div className="min-w-0 space-y-7">
          <Section title="Your invoices" count={hub.invoices.length}><Invoices items={hub.invoices} /></Section>
          <Section title="How you are doing"><Score card={hub.scorecard} /></Section>
          <Past jobs={past} requests={hub.requests.filter((r) => !open.includes(r) && !waiting.includes(r))} />
          <p className="px-1 text-sm text-muted">Save this page to your phone's home screen. It is always up to date, and you never need a password.</p>
        </div>
      </div>
      {invoicing && <HubInvoiceDialog token={token} hub={hub} jobId={invoicing.job} onHub={onHub} onClose={() => setInvoicing(null)} />}
    </PortalShell>
  );
}

/** Links come as full addresses; staying inside the app keeps the page from reloading. */
function localPath(url: string): string {
  try { return new URL(url).pathname; } catch { return url; }
}

const Section = ({ title, count, children }: { title: string; count?: number; children: ReactNode }) => (
  <section aria-label={title}>
    <h2 className="mb-2 flex items-baseline gap-2 px-1 text-xl">{title}{!!count && <span className="num font-sans text-sm font-normal text-muted">{count}</span>}</h2>
    {children}
  </section>
);
const Quiet = ({ children }: { children: ReactNode }) => <p className="rounded border border-line bg-panel px-4 py-5 text-muted">{children}</p>;

/** Expired papers stop a vendor from getting new requests, so they hear about it before that happens. */
function Expiry({ hub }: { hub: Hub }) {
  const papers = ([["licence", hub.license_expires_on], ["insurance", hub.insurance_expires_on]] as const)
    .flatMap(([name, day]) => (day && daysUntil(day) <= 30 ? [{ name, day, days: daysUntil(day) }] : []));
  if (!papers.length) return null;
  const { email, name } = hub.company;
  return (
    <div className="mb-6 flex flex-wrap items-center gap-x-4 gap-y-3 rounded border border-flag bg-flag-soft px-4 py-3">
      <ShieldAlert className="size-5 shrink-0 text-flag-text" aria-hidden />
      <div className="min-w-0 flex-1 basis-56">
        {papers.map((p) => <p key={p.name} className="font-medium">Your {p.name} {p.days < 0 ? `expired on ${fmtDate(p.day)}` : p.days === 0 ? "expires today" : `expires on ${fmtDate(p.day)}, in ${plural(p.days, "day")}`}</p>)}
        <p className="text-sm">Send {name} the new one to keep getting requests.</p>
      </div>
      {email && <a href={`mailto:${email}?subject=${encodeURIComponent(`${hub.partner_company}: new ${papers.map((p) => p.name).join(" and ")}`)}`} className={buttonClass("secondary", "lg")}>Email it</a>}
    </div>
  );
}

const PAY: Record<S["PublicHubInvoice"]["status"], { label: string; tone: Tone }> = {
  received: { label: "Being checked", tone: "neutral" }, approved: { label: "Approved", tone: "action" }, disputed: { label: "Question for you", tone: "flag" }, paid: { label: "Paid", tone: "clear" },
};

function Invoices({ items }: { items: S["PublicHubInvoice"][] }) {
  const [all, setAll] = useState(false);
  if (!items.length) return <Quiet>Send your invoices here and follow them until they are paid.</Quiet>;
  const order = { disputed: 0, received: 1, approved: 1, paid: 2 };
  const sorted = [...items].sort((a, b) => order[a.status] - order[b.status]);
  const shown = all ? sorted : sorted.slice(0, 5);
  return (
    <div className="rounded border border-line bg-panel">
      <ul className="divide-y divide-line">
        {shown.map((i, at) => (
          <li key={`${i.number}-${at}`} className="px-4 py-3">
            <div className="flex items-baseline justify-between gap-3"><span className="min-w-0 truncate font-medium">{i.number}</span><span className="num shrink-0 font-medium">{fmtMoney(i.total, i.currency)}</span></div>
            <div className="mt-1 flex items-center justify-between gap-3 text-sm text-muted">
              <span className="num">{i.paid_at ? `Paid on ${fmtDate(i.paid_at)}` : i.due_on ? `Due ${fmtDate(i.due_on)}` : (i.shipment_ref ?? "")}</span>
              <Tag tone={PAY[i.status].tone}>{PAY[i.status].label}</Tag>
            </div>
            {i.status === "disputed" && i.note && <p className="mt-1 text-sm">{i.note}</p>}
          </li>
        ))}
      </ul>
      {items.length > 5 && <button type="button" onClick={() => setAll(!all)} className="min-h-11 w-full border-t border-line text-sm font-medium text-action hover:bg-sunken">{all ? "Show fewer" : `Show all ${items.length}`}</button>}
    </div>
  );
}

const hours = (h: number) => fmtHours(h >= 10 ? Math.round(h) : h);

function Score({ card }: { card: S["Scorecard"] }) {
  const above = card.price_index != null ? Math.round((card.price_index - 1) * 100) : null;
  const lines: { value: string; text: string }[] = [
    ...(card.median_response_hours != null ? [{ value: hours(card.median_response_hours), text: card.median_response_hours <= 6 ? "is your usual time to answer. That is fast" : "is your usual time to answer. Faster answers win more" }] : []),
    ...(card.requests ? [{ value: `${card.answered} of ${card.requests}`, text: "requests answered" }] : []),
    ...(card.offers ? [{ value: `${card.wins} of ${card.offers}`, text: "of your prices won the job" }] : []),
    ...(above != null && card.offers >= 3 ? [{ value: above <= 0 ? "Lowest" : `${above}%`, text: above <= 0 ? "Your price is usually the best one" : "above the lowest price, on average" }] : []),
    ...(card.on_time_pct != null ? [{ value: fmtPct(card.on_time_pct), text: `of ${plural(card.shipments, "shipment")} arrived on time` }] : []),
    ...(card.invoice_accuracy_pct != null ? [{ value: fmtPct(card.invoice_accuracy_pct), text: "of your invoices matched the agreed price" }] : []),
  ];
  if (!lines.length) return <Quiet>After your first few prices and jobs, you will see here how you compare.</Quiet>;
  return (
    <dl className="divide-y divide-line rounded border border-line bg-panel">
      {lines.map((l) => (
        <div key={l.text} className="grid grid-cols-[84px_minmax(0,1fr)] items-baseline gap-3 px-4 py-2.5">
          <dt className="num font-head text-xl font-semibold">{l.value}</dt><dd>{l.text}</dd>
        </div>
      ))}
    </dl>
  );
}

function requestResult(r: S["PublicHubRequest"]): { label: string; tone: Tone } {
  if (r.outcome === "won") return { label: "You won it", tone: "clear" };
  if (r.outcome === "lost") return { label: "Not this time", tone: "neutral" };
  return { sent: { label: "Open", tone: "transit" as const }, viewed: { label: "Open", tone: "transit" as const }, queued: { label: "Open", tone: "transit" as const }, answered: { label: "Price sent", tone: "transit" as const }, declined: { label: "You passed", tone: "neutral" as const }, closed: { label: "Closed", tone: "neutral" as const } }[r.status];
}

const RequestList = ({ items, bare }: { items: S["PublicHubRequest"][]; bare?: boolean }) => (
  <ul className={cn("divide-y divide-line", !bare && "rounded border border-line bg-panel")}>
    {items.map((r) => (
      <li key={r.url}>
        <Link to={localPath(r.url)} className="flex min-h-12 items-center gap-3 px-4 py-2 hover:bg-sunken">
          <span className="min-w-0 flex-1"><span className="block truncate font-medium">{r.origin || r.destination ? `${r.origin ?? "?"} to ${r.destination ?? "?"}` : (r.commodity ?? r.ref)}</span><span className="block font-ref text-xs text-muted">{r.ref}</span></span>
          <Tag tone={requestResult(r).tone}>{requestResult(r).label}</Tag>
        </Link>
      </li>
    ))}
  </ul>
);

function Past({ jobs, requests }: { jobs: S["PublicHubJob"][]; requests: S["PublicHubRequest"][] }) {
  if (!jobs.length && !requests.length) return null;
  return (
    <div className="space-y-2">
      {jobs.length > 0 && (
        <Fold title="Finished jobs" count={jobs.length}>
          <ul className="divide-y divide-line">
            {jobs.map((j) => {
              const done = j.milestones.find((m) => m.code === "delivered")?.done_at;
              return (
                <li key={j.shipment_id} className="flex min-h-12 items-center gap-3 px-4 py-2">
                  <span className="min-w-0 flex-1"><span className="block truncate font-medium">{j.origin ?? "?"} to {j.destination ?? "?"}</span><span className="block font-ref text-xs text-muted">{j.ref}</span></span>
                  <span className="shrink-0 text-sm text-muted">{done ? fmtDate(done) : "Cancelled"}</span>
                </li>
              );
            })}
          </ul>
        </Fold>
      )}
      {requests.length > 0 && <Fold title="Past requests" count={requests.length}><RequestList items={requests} bare /></Fold>}
    </div>
  );
}

const Fold = ({ title, count, children }: { title: string; count: number; children: ReactNode }) => (
  <details className="group rounded border border-line bg-panel">
    <summary className="flex min-h-12 cursor-pointer list-none items-center gap-2 rounded px-4 font-medium [&::-webkit-details-marker]:hidden">
      <span className="flex-1">{title} <span className="num font-normal text-muted">{count}</span></span>
      <ChevronDown className="size-4 text-muted transition-transform group-open:rotate-180" aria-hidden />
    </summary>
    <div className="border-t border-line">{children}</div>
  </details>
);
