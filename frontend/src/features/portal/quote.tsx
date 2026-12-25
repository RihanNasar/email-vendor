import { useState } from "react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, CircleSlash, Clock, MapPin, Printer } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { cn } from "@/lib/cn";
import { daysUntil, fmtDate, fmtMoney, plural } from "@/lib/format";
import { Button, buttonClass, Dialog, Field, Textarea } from "@/ui";
import { PortalError, PortalLoading, PortalShell } from "./portal-shell";
import { QuoteDocument } from "./quote-document";
import { StatusNote } from "./rate-result";

type Quote = S["PublicQuote"];
const REASONS = ["The price is too high", "The timing does not work", "We chose someone else", "We no longer need it"];

/** Where a customer reads the price and says yes. */
export function QuotePortal() {
  const token = useParams().token ?? "";
  const qc = useQueryClient();
  const key = ["public", "quote", token];
  const quote = useQuery({ queryKey: key, queryFn: () => call(client.GET("/api/v1/public/quote/{token}", { params: { path: { token } } })) });
  const [asking, setAsking] = useState<"accept" | "decline" | null>(null);

  if (quote.isPending) return <PortalLoading title="Your quote" />;
  if (quote.isError) return <PortalError error={quote.error} retry={() => void quote.refetch()} />;
  const q = quote.data;
  const open = q.status === "open";
  const total = fmtMoney(q.total, q.currency);
  const left = q.valid_until ? daysUntil(q.valid_until) : null;
  const mail = q.company.email && `mailto:${q.company.email}?subject=${encodeURIComponent(`[${q.ref}] Your quote`)}`;

  return (
    <PortalShell company={q.company} title={`Quote ${q.ref}`} meta={q.customer_name && <span>For {q.customer_name}</span>}
      actions={<Button icon={<Printer className="size-4" />} onClick={() => window.print()}>Print or save as PDF</Button>}>
      {q.status === "accepted" && (
        <StatusNote good icon={<CircleCheck />} title={`You accepted this quote at ${total}`} action={q.tracking_url && <a href={q.tracking_url} className={buttonClass("primary")}><MapPin className="size-4" aria-hidden />Follow your {q.kind === "supply" ? "order" : "shipment"}</a>}>
          {q.company.name} is arranging it now and will be in touch if they need anything from you.
        </StatusNote>
      )}
      {q.status === "declined" && <StatusNote icon={<CircleSlash />} title="You declined this quote" action={mail && <a href={mail} className={buttonClass()}>Write to {q.company.name}</a>}>Changed your mind, or need a different option? Send a short note and they will look at it again.</StatusNote>}
      {q.status === "expired" && <StatusNote icon={<Clock />} title={`This price ended on ${fmtDate(q.valid_until)}`} action={mail && <a href={`${mail}&body=${encodeURIComponent(`Could you send us an updated price for ${q.ref}?`)}`} className={buttonClass("primary")}>Ask for a new price</a>}>Rates move, so it can no longer be accepted here.</StatusNote>}

      <div className={cn("grid items-start gap-4 lg:gap-6 print:block", open && "lg:grid-cols-[minmax(0,1fr)_300px]")}>
        <article className="min-w-0 rounded border border-line bg-panel p-4 md:p-7 print:border-0 print:p-0"><QuoteDocument quote={q} /></article>
        {open && (
          // One panel: beside the quote on a wide screen, under the thumb on a phone.
          <aside aria-label="Your answer" className="sticky bottom-0 -mx-4 border-t border-line bg-panel px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3 md:mx-0 md:rounded md:border md:p-5 lg:bottom-auto lg:top-6 print:hidden">
            <div className="flex items-baseline justify-between gap-3 lg:block">
              <p className="num font-head text-2xl font-semibold leading-tight lg:text-3xl">{total}</p>
              {left != null && <p className={cn("text-sm", left <= 2 ? "font-medium text-flag-text" : "text-muted")}>{left === 0 ? "Last day to accept" : `Valid for ${plural(left, "more day")}`}</p>}
            </div>
            <div className="mt-3 flex gap-2 lg:mt-4 lg:flex-col">
              <Button variant="primary" size="lg" className="flex-1 lg:w-full lg:flex-none" onClick={() => setAsking("accept")}>Accept quote</Button>
              <Button size="lg" variant="ghost" className="lg:w-full" onClick={() => setAsking("decline")}>Decline</Button>
            </div>
            {mail && <p className="mt-3 hidden text-sm text-muted lg:block">Questions first? <a href={mail} className="text-action underline underline-offset-2">Write to us</a>{q.company.phone && ` or call ${q.company.phone}`}.</p>}
          </aside>
        )}
      </div>
      {asking && <Decide quote={q} token={token} decision={asking} onClose={() => setAsking(null)} onDone={(next) => { setAsking(null); qc.setQueryData(key, next); window.scrollTo({ top: 0 }); }} />}
    </PortalShell>
  );
}

function Decide({ quote: q, token, decision, onClose, onDone }: { quote: Quote; token: string; decision: "accept" | "decline"; onClose: () => void; onDone: (next: Quote) => void }) {
  const [note, setNote] = useState("");
  const accept = decision === "accept";
  const send = useMutation({ mutationFn: () => call(client.POST("/api/v1/public/quote/{token}/decision", { params: { path: { token } }, body: { decision, note: note.trim() } })), onSuccess: onDone });
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()} title={accept ? "Accept this quote?" : "Decline this quote?"}
      footer={<><Button variant="ghost" onClick={onClose}>Back</Button><Button variant="primary" loading={send.isPending} onClick={() => send.mutate()}>{accept ? `Accept at ${fmtMoney(q.total, q.currency)}` : "Decline quote"}</Button></>}>
      <div className="space-y-4">
        {accept && <p>You are ordering this from {q.company.name} for <strong className="num font-semibold">{fmtMoney(q.total, q.currency)}</strong>. They start arranging it right away.</p>}
        {!accept && <div className="flex flex-wrap gap-2" role="group" aria-label="Reason">{REASONS.map((r) => <Button key={r} aria-pressed={note === r} className={note === r ? "border-action bg-action-soft text-action" : undefined} onClick={() => setNote(note === r ? "" : r)}>{r}</Button>)}</div>}
        <Field label={accept ? "Your order number or a note" : "Tell them more"} optional><Textarea rows={3} maxLength={accept ? 1000 : 255} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
        {send.isError && <p role="alert" className="text-sm font-medium text-over">{send.error.message}</p>}
      </div>
    </Dialog>
  );
}
