import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Inbox, Mail, Pencil, Phone, UserRound } from "lucide-react";
import { ApiError, call, client, type S } from "@/api/client";
import { keys, useCan, useCompany } from "@/api/hooks";
import { fmtAgo, fmtDate, fmtMoney, fmtPct, plural } from "@/lib/format";
import { QUOTE_STAGE, SHIPMENT_STATUS } from "@/lib/labels";
import { Button, buttonClass, Empty, ErrorState, PageBody, PageHeader, Panel, Ref, Route, Skeleton, SkeletonRows, Tag } from "@/ui";
import { CustomerForm } from "./customer-form";

type Customer = S["CustomerOut"];

export function CustomerPage() {
  const id = Number(useParams().id);
  const canEdit = useCan("contacts");
  const company = useCompany();
  const [editing, setEditing] = useState(false);
  const query = useQuery({ queryKey: [...keys.customers, id], queryFn: () => call(client.GET("/api/v1/customers/{customer_id}", { params: { path: { customer_id: id } } })), enabled: Number.isInteger(id) });

  if (!Number.isInteger(id) || (query.error instanceof ApiError && query.error.status === 404))
    return <Empty title="No such customer" action={<Link to="/customers" className="font-medium text-action hover:underline">All customers</Link>}>Check the link, or find them in the list.</Empty>;
  if (query.isError) return <ErrorState error={query.error} retry={() => void query.refetch()} />;
  if (!query.data) return (
    <div role="status" aria-label="Loading">
      <div className="space-y-2 border-b border-line bg-panel px-4 pb-4 pt-5 md:px-6"><Skeleton className="h-6 w-64" /><Skeleton className="h-3.5 w-40" /></div>
      <PageBody><div className="rounded border border-line bg-panel"><SkeletonRows /></div></PageBody>
    </div>
  );
  const c = query.data;
  const base = company?.base_currency ?? "USD";
  return (
    <>
      <PageHeader
        title={<><Link to="/customers" aria-label="All customers" className="-ml-1.5 mr-1 inline-grid size-8 place-items-center rounded align-[-4px] text-muted hover:bg-ink/[0.07] hover:text-ink"><ArrowLeft className="size-5" /></Link>{c.name}</>}
        meta={<span>{c.last_contact_at ? `Last contact ${fmtAgo(c.last_contact_at)}` : "No mail with them yet"}</span>}
        actions={<>
          {c.phone && <a href={`tel:${c.phone.replace(/[^\d+]/g, "")}`} className={buttonClass("secondary", "md", "lg:hidden")}><Phone className="size-4" aria-hidden />Call</a>}
          <Link to={`/inbox?customer_id=${c.id}`} className={buttonClass()}><Inbox className="size-4" aria-hidden />Conversations</Link>
          {canEdit && <Button icon={<Pencil className="size-4" />} onClick={() => setEditing(true)}>Edit</Button>}
        </>} />
      <PageBody className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px] lg:gap-6">
        <div className="min-w-0 space-y-4 lg:space-y-6">
          <p className="max-w-prose text-lg"><Business customer={c} base={base} /></p>
          <Panel title="Recent quotes" flush>
            {c.recent_quotes.length ? <ul className="divide-y divide-line">{c.recent_quotes.map((q) => <QuoteItem key={q.id} quote={q} />)}</ul> : <p className="p-4 text-sm text-muted">No quotes for them yet.</p>}
          </Panel>
          <Panel title="Recent shipments" flush>
            {c.recent_shipments.length ? <ul className="divide-y divide-line">{c.recent_shipments.map((s) => <ShipmentItem key={s.id} shipment={s} />)}</ul> : <p className="p-4 text-sm text-muted">No shipments yet. A quote they accept becomes one.</p>}
          </Panel>
        </div>
        <Details customer={c} standard={company?.default_markup_pct} />
      </PageBody>
      {editing && <CustomerForm customer={c} onClose={() => setEditing(false)} />}
    </>
  );
}

/** The relationship in a sentence. */
function Business({ customer: c, base }: { customer: Customer; base: string }) {
  if (!c.quotes) return <span className="text-muted">You have not quoted {c.name} yet.</span>;
  const strong = "font-semibold num";
  return (
    <>
      {c.won ? <>They accepted <span className={strong}>{c.won}</span> of <span className={strong}>{plural(c.quotes, "quote")}</span></> : <><span className={strong}>{plural(c.quotes, "quote")}</span> so far, none won</>}
      {c.revenue_base > 0 && <>, worth <span className={strong}>{fmtMoney(c.revenue_base, base, { cents: false })}</span></>}.
      {c.win_rate_pct != null && <> You win <span className={strong}>{fmtPct(c.win_rate_pct)}</span> of the ones they decide.</>}
      {" "}{c.active_shipments ? <><span className={strong}>{plural(c.active_shipments, "shipment")}</span> on the move.</> : "Nothing is moving for them now."}
    </>
  );
}

const itemClass = "flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3 hover:bg-sunken focus-visible:ring-inset focus-visible:ring-offset-0 sm:flex-nowrap";

function QuoteItem({ quote: q }: { quote: S["QuoteRow"] }) {
  const stage = QUOTE_STAGE[q.stage];
  return (
    <li>
      <Link to={`/quotes/${q.id}`} className={itemClass}>
        <Ref className="w-16 shrink-0 text-action">{q.ref}</Ref>
        <span className="order-last min-w-0 basis-full sm:order-none sm:flex-1 sm:basis-0">
          {q.origin || q.destination ? <Route from={q.origin} to={q.destination} mode={q.mode} /> : <span className="block truncate">{q.commodity ?? "Details to come"}</span>}
        </span>
        <span className="num ml-auto whitespace-nowrap font-medium sm:ml-0">{fmtMoney(q.sell_total, q.sell_currency) || <span className="text-sm font-normal text-muted">Not priced</span>}</span>
        <span className="flex w-24 justify-end"><Tag tone={stage.tone}>{stage.label}</Tag></span>
        <span className="hidden w-16 shrink-0 text-right text-sm text-muted sm:block">{fmtDate(q.created_at)}</span>
      </Link>
    </li>
  );
}

function ShipmentItem({ shipment: s }: { shipment: S["ShipmentRow"] }) {
  const status = SHIPMENT_STATUS[s.status];
  return (
    <li>
      <Link to={`/shipments/${s.id}`} className={itemClass}>
        <Ref className="w-16 shrink-0 text-action">{s.ref}</Ref>
        <span className="order-last min-w-0 basis-full sm:order-none sm:flex-1 sm:basis-0">
          <Route from={s.origin} to={s.destination} mode={s.mode} />
          {s.exception && <span className="block truncate text-sm text-over">On hold: {s.exception}</span>}
        </span>
        <span className="ml-auto whitespace-nowrap text-sm text-muted sm:ml-0">{s.status === "delivered" ? "" : s.eta ? `ETA ${fmtDate(s.eta)}` : "No ETA"}</span>
        <span className="flex w-24 justify-end"><Tag tone={status.tone}>{status.label}</Tag></span>
      </Link>
    </li>
  );
}

function Details({ customer: c, standard }: { customer: Customer; standard?: number }) {
  return (
    <aside className="min-w-0 divide-y divide-line self-start rounded border border-line bg-panel [&>section]:p-4 [&_h2]:mb-2 [&_h2]:text-lg">
      <section>
        <h2>Contact</h2>
        <ul className="space-y-2 [&_svg]:mt-0.5 [&_svg]:size-4 [&_svg]:shrink-0 [&_svg]:text-muted">
          {c.contact_name && <li className="flex gap-2.5"><UserRound aria-hidden />{c.contact_name}</li>}
          {c.email && <li className="flex gap-2.5"><Mail aria-hidden /><a href={`mailto:${c.email}`} className="min-w-0 break-all text-action hover:underline">{c.email}</a></li>}
          {c.phone && <li className="flex gap-2.5"><Phone aria-hidden /><a href={`tel:${c.phone.replace(/[^\d+]/g, "")}`} className="num text-action hover:underline">{c.phone}</a></li>}
          {!c.contact_name && !c.email && !c.phone && <li className="text-sm text-muted">No contact details yet.</li>}
        </ul>
        {c.domain && <p className="mt-3 text-sm text-muted">Mail from anyone at <span className="text-ink">{c.domain}</span> is filed here.</p>}
      </section>
      <section>
        <h2>Usual markup</h2>
        <p className="num">{c.default_markup_pct != null ? `${c.default_markup_pct}%` : <>{standard != null && `${standard}%`} <span className="text-sm text-muted">your standard</span></>}</p>
      </section>
      <section>
        <h2>Notes</h2>
        {c.notes ? <p className="whitespace-pre-line">{c.notes}</p> : <p className="text-sm text-muted">No notes. Use Edit to add what your team should know.</p>}
      </section>
    </aside>
  );
}
