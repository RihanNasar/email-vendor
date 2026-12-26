/** What we already know about this conversation: the quote, the shipment, who is writing, and what happened. */
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { FilePlus2, Link2, Mail, Phone } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { keys, useCan, useCompany } from "@/api/hooks";
import { numberIn, showAddress } from "@/lib/address";
import { fmtDate, fmtHours, fmtMoney, fmtPct, plural } from "@/lib/format";
import { DOC_TYPE, PARTNER_KIND, SHIPMENT_STATUS } from "@/lib/labels";
import { Button, CopyButton, ContainerNo, History, MilestoneRail, Ref, Route, Skeleton, Tag } from "@/ui";
import { QuoteSection } from "./context-quote";
import type { Thread } from "./use-inbox";

export function Section({ title, aside, children }: { title: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <section className="border-b border-line px-4 py-4 last:border-b-0">
      <div className="mb-2.5 flex min-h-7 items-center justify-between gap-2"><h2 className="text-lg">{title}</h2>{aside}</div>
      {children}
    </section>
  );
}

export const SectionSkeleton = () => <div className="space-y-2.5" role="status" aria-label="Loading"><Skeleton className="h-4 w-3/4" /><Skeleton className="h-4 w-1/2" /><Skeleton className="h-4 w-2/3" /></div>;

/** Label and value on one line, for facts nobody edits here. */
function Facts({ rows }: { rows: [string, ReactNode][] }) {
  const shown = rows.filter(([, v]) => v != null && v !== "");
  if (!shown.length) return null;
  return <dl className="space-y-1 text-sm">{shown.map(([k, v]) => <div key={k} className="flex justify-between gap-4"><dt className="shrink-0 text-muted">{k}</dt><dd className="num min-w-0 truncate text-right font-medium">{v}</dd></div>)}</dl>;
}

export function ContextPanel({ thread, onEvidence, onStartQuote, startingQuote, onLink }: { thread: Thread; onEvidence: (text: string) => void; onStartQuote: () => void; startingQuote: boolean; onLink: () => void }) {
  const canEdit = useCan("mail");
  const suggestsQuote = ["quote_request", "customs"].includes(thread.category);
  return (
    <>
      {thread.quote && <QuoteSection id={thread.quote.id} onEvidence={onEvidence} />}
      {thread.shipment && <ShipmentSection id={thread.shipment.id} />}
      {!thread.quote && !thread.shipment && canEdit && (
        <Section title={suggestsQuote ? "This looks like a request" : "Nothing linked"}>
          <p className="mb-3 text-sm text-muted">{suggestsQuote ? "Start a quote and the details in this mail are filled in for you to check." : "Link the quote or shipment this is about, or start a quote from it."}</p>
          <div className="flex flex-wrap gap-2">
            <Button variant={suggestsQuote ? "primary" : "secondary"} size="sm" className="h-8" loading={startingQuote} icon={<FilePlus2 className="size-4" />} onClick={onStartQuote}>Start a quote</Button>
            <Button size="sm" className="h-8" icon={<Link2 className="size-4" />} onClick={onLink}>Link</Button>
          </div>
        </Section>
      )}
      {thread.customer ? <CustomerSection id={thread.customer.id} /> : thread.partner ? <VendorSection id={thread.partner.id} /> : (
        <Section title={thread.contact_name || "Unknown sender"}><p className="break-all text-sm text-muted">{thread.contact_email && showAddress(thread.contact_email)}</p><p className="mt-1 text-sm text-muted">Not a customer or vendor on file yet.</p></Section>
      )}
      <Section title="History"><History events={[...thread.events].reverse()} /></Section>
    </>
  );
}

function ShipmentSection({ id }: { id: number }) {
  const { data: s, isError } = useQuery({ queryKey: [...keys.shipments, "detail", id], queryFn: () => call(client.GET("/api/v1/shipments/{shipment_id}", { params: { path: { shipment_id: id } } })) });
  if (isError) return <Section title="Shipment"><p className="text-sm text-muted">The shipment did not load.</p></Section>;
  if (!s) return <Section title="Shipment"><SectionSkeleton /></Section>;
  const last = s.milestones.filter((m) => m.done_at).at(-1);
  const missing = s.documents.filter((d) => d.required && d.status === "missing");
  const status = SHIPMENT_STATUS[s.status];
  return (
    <Section title="Shipment" aside={<span className="flex items-center gap-2"><Ref to={`/shipments/${s.id}`}>{s.ref}</Ref><Tag tone={status.tone}>{status.label}</Tag></span>}>
      <p className="mb-3 text-sm font-medium"><Route from={s.origin} to={s.destination} mode={s.mode} /></p>
      <MilestoneRail milestones={s.milestones} held={Boolean(s.exception)} />
      <p className="mb-3 mt-1.5 text-sm">{last ? <>{last.label} <span className="text-muted">{fmtDate(last.done_at)}</span></> : <span className="text-muted">Not started yet</span>}</p>
      {s.exception && <p className="mb-3 rounded-sm bg-over-soft px-2 py-1.5 text-sm text-over">On hold: {s.exception}</p>}
      <Facts rows={[
        ["Arrival", s.eta && fmtDate(s.eta)],
        ["Container", s.container_no && <span className="flex flex-col items-end gap-0.5">{s.container_no.split(/\s*[,;]\s*/).filter(Boolean).map((no) => <ContainerNo key={no} value={no} />)}</span>],
        ["Free time", s.free_time && !s.free_time.stopped && <span className={s.free_time.days_left < 0 ? "text-over" : undefined}>{s.free_time.days_left < 0 ? `${plural(-s.free_time.days_left, "day")} over` : `${plural(s.free_time.days_left, "day")} left`}</span>],
        ["Next", s.next_step],
      ]} />
      {missing.length > 0 && <p className="mt-2 text-sm text-flag-text">Missing: {missing.map((d) => DOC_TYPE[d.doc_type].toLowerCase()).join(", ")}</p>}
      <div className="mt-3"><CopyButton text={new URL(s.tracking_url, location.origin).href}>Copy tracking link</CopyButton></div>
    </Section>
  );
}

const Contact = ({ email, phone }: { email?: string | null; phone?: string | null }) => (
  <div className="mb-3 space-y-1 text-sm">
    {email && !numberIn(email) && <p className="flex items-center gap-2"><Mail className="size-3.5 shrink-0 text-muted" aria-hidden /><span className="min-w-0 truncate">{email}</span></p>}
    {/* The number on file, not one from the mail: the one to call when something looks wrong. */}
    {phone && <p className="flex items-center gap-2"><Phone className="size-3.5 shrink-0 text-muted" aria-hidden /><a href={`tel:${phone.replace(/[^\d+]/g, "")}`} className="num link">{phone}</a></p>}
  </div>
);

function CustomerSection({ id }: { id: number }) {
  const currency = useCompany()?.base_currency;
  const { data: c, isError } = useQuery({ queryKey: [...keys.customers, "detail", id], queryFn: () => call(client.GET("/api/v1/customers/{customer_id}", { params: { path: { customer_id: id } } })) });
  if (isError) return <Section title="Customer"><p className="text-sm text-muted">The customer did not load.</p></Section>;
  if (!c) return <Section title="Customer"><SectionSkeleton /></Section>;
  return (
    <Section title={c.name} aside={<Link to={`/customers/${c.id}`} className="shrink-0 text-sm link">Customer</Link>}>
      <Contact email={c.email} phone={c.phone} />
      <Facts rows={[["Quotes won", `${c.won} of ${c.quotes}`], ["Active shipments", c.active_shipments || ""], ["Business so far", c.revenue_base > 0 ? fmtMoney(Math.round(c.revenue_base), currency) : ""]]} />
      {c.notes && <p className="mt-2.5 whitespace-pre-wrap border-l-2 border-line pl-2.5 text-sm text-muted">{c.notes}</p>}
    </Section>
  );
}

const COMPLIANCE: Record<S["PartnerRow"]["compliance"], ReactNode> = {
  ok: <span className="text-clear">In date</span>,
  expiring: <span className="text-flag-text">Expiring soon</span>,
  expired: <span className="text-over">Expired</span>,
  unknown: "",
};

function VendorSection({ id }: { id: number }) {
  const { data: p, isError } = useQuery({ queryKey: [...keys.partners, "detail", id], queryFn: () => call(client.GET("/api/v1/partners/{partner_id}", { params: { path: { partner_id: id } } })) });
  if (isError) return <Section title="Vendor"><p className="text-sm text-muted">The vendor did not load.</p></Section>;
  if (!p) return <Section title="Vendor"><SectionSkeleton /></Section>;
  const card = p.scorecard;
  return (
    <Section title={p.company} aside={<Link to={`/vendors/${p.id}`} className="shrink-0 text-sm link">{PARTNER_KIND[p.kind]}</Link>}>
      <Contact email={p.email} phone={p.phone} />
      <Facts rows={[
        ["Score", card.score != null && `${card.score} of 100`],
        ["Answers", card.response_rate_pct != null && `${fmtPct(card.response_rate_pct)}${card.median_response_hours != null ? `, in ${fmtHours(card.median_response_hours)}` : ""}`],
        ["On time", fmtPct(card.on_time_pct)],
        ["Licence, insurance", COMPLIANCE[p.compliance]],
        ["Waiting on them", p.open_requests ? plural(p.open_requests, "rate request") : ""],
      ].filter((r): r is [string, ReactNode] => Boolean(r[1]))} />
    </Section>
  );
}
