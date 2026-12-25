import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Building2, Mail, Pencil } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { keys, useAction, useCan, useCustomers, useTeam } from "@/api/hooks";
import { fmtDateTime } from "@/lib/format";
import { Aside, Button, History, IconButton, Input, NoteBox, Select, Skeleton } from "@/ui";
import { type Quote, usePatchQuote, useQuoteEvents } from "./hooks";
import { fromLocalInput, toLocalInput } from "./time";

const Row = ({ label, children }: { label: string; children: ReactNode }) => (
  <div className="grid min-h-9 grid-cols-[76px_minmax(0,1fr)] items-center gap-2"><dt className="text-sm text-muted">{label}</dt><dd className="min-w-0">{children}</dd></div>
);

export function QuoteSide({ quote, editable, request }: { quote: Quote; editable: boolean; request?: ReactNode }) {
  const canEdit = useCan("quotes");
  const patch = usePatchQuote(quote.id);
  const team = useTeam().data?.filter((u) => u.active && ["owner", "admin", "operator", "sales"].includes(u.role)) ?? [];
  const events = useQuoteEvents(quote.id);
  const [due, setDue] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const note = useAction<string, S["EventOut"]>({
    run: (text) => call(client.POST("/api/v1/quotes/{quote_id}/notes", { params: { path: { quote_id: quote.id } }, body: { text } })),
    refresh: [[...keys.quotes, quote.id, "events"]],
  });
  const saveDue = () => {
    if (due != null && due !== toLocalInput(quote.due_at)) patch.mutate({ due_at: fromLocalInput(due) }, { onSettled: () => setDue(null) });
    else setDue(null);
  };
  const shown = all ? events.data : events.data?.slice(0, 8);

  return (
    <Aside label="About this quote" className="w-full">
      {request && <div className="!pb-2 !pt-1">{request}</div>}
      <section>
        <h2>Details</h2>
        <dl className="-my-1 space-y-1">
          <Row label="Customer"><CustomerPick quote={quote} editable={editable} onPick={(customer_id) => patch.mutate({ customer_id })} /></Row>
          <Row label="Came from">
            {quote.thread_id ? <Link to={`/inbox/${quote.thread_id}`} className="inline-flex items-center gap-1.5 link"><Mail className="size-4" aria-hidden />Open the conversation</Link> : <span className="text-muted">Entered by hand</span>}
          </Row>
          <Row label="Owner">
            {editable ? (
              <Select aria-label="Owner" value={quote.owner?.id ?? ""} onChange={(e) => patch.mutate({ owner_id: e.target.value ? Number(e.target.value) : null })}>
                <option value="">Nobody yet</option>
                {quote.owner && !team.some((u) => u.id === quote.owner!.id) && <option value={quote.owner.id}>{quote.owner.name}</option>}
                {team.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
              </Select>
            ) : quote.owner?.name ?? <span className="text-muted">Nobody</span>}
          </Row>
          <Row label="Answer by">
            {editable ? <Input type="datetime-local" aria-label="Answer the customer by" value={due ?? toLocalInput(quote.due_at)} onChange={(e) => setDue(e.target.value)} onBlur={saveDue} onKeyDown={(e) => { if (e.key === "Enter") saveDue(); if (e.key === "Escape") setDue(null); }} />
              : quote.due_at ? fmtDateTime(quote.due_at) : <span className="text-muted">No deadline</span>}
          </Row>
          <Row label="Received"><span className="text-sm">{fmtDateTime(quote.created_at)}</span></Row>
        </dl>
      </section>
      <section>
        <h2>Notes and history</h2>
        {canEdit && <div className="mb-4 border-b border-line pb-4"><NoteBox onAdd={(text) => note.mutateAsync(text)} pending={note.isPending} /></div>}
        {events.isPending ? <div className="space-y-3"><Skeleton className="h-8" /><Skeleton className="h-8" /><Skeleton className="h-8" /></div>
          : events.isError ? <p className="text-sm text-muted">{events.error.message} <button type="button" className="link" onClick={() => void events.refetch()}>Try again</button></p>
          : <History events={shown ?? []} />}
        {(events.data?.length ?? 0) > 8 && <Button size="sm" variant="ghost" className="-ml-2 mt-3" onClick={() => setAll(!all)}>{all ? "Show less" : `Show all ${events.data!.length}`}</Button>}
      </section>
    </Aside>
  );
}

function CustomerPick({ quote, editable, onPick }: { quote: Quote; editable: boolean; onPick: (id: number) => void }) {
  const [picking, setPicking] = useState(false);
  const customers = useCustomers({ limit: 500 }).data?.items ?? [];
  if (picking)
    return (
      <Select autoFocus aria-label="Customer" value={quote.customer?.id ?? ""} onBlur={() => setPicking(false)} onChange={(e) => { setPicking(false); if (e.target.value) onPick(Number(e.target.value)); }}>
        <option value="">Choose a customer</option>
        {customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
      </Select>
    );
  return (
    <span className="flex items-center gap-2">
      {quote.customer ? <Link to={`/customers/${quote.customer.id}`} className="inline-flex min-w-0 items-center gap-1.5 link"><Building2 className="size-4 shrink-0" aria-hidden /><span className="truncate">{quote.customer.name}</span></Link> : <span className="text-muted">Not linked</span>}
      {editable && <IconButton size="sm" label={quote.customer ? "Change the customer" : "Choose the customer"} className="ml-auto text-muted [&_svg]:size-3.5" onClick={() => setPicking(true)}><Pencil /></IconButton>}
    </span>
  );
}
