import { useState } from "react";
import { call, client } from "@/api/client";
import { useCompany } from "@/api/hooks";
import { showAddress } from "@/lib/address";
import { fmtDate, fmtMoney } from "@/lib/format";
import { Button, Dialog, Field, Route, Textarea } from "@/ui";
import { type Quote, useQuoteAction, useQuoteMailToast } from "./hooks";
import { marginOf } from "./money";

function letter(quote: Quote, sender: string[]): string {
  const route = quote.origin && quote.destination ? `${quote.origin} to ${quote.destination}` : quote.ref;
  return [
    `Hello${quote.contact_name ? ` ${quote.contact_name}` : ""},`,
    `Here is our price for ${route}: ${fmtMoney(quote.sell_total, quote.sell_currency)}.${quote.valid_until ? ` It is valid until ${fmtDate(quote.valid_until)}.` : ""}`,
    `See the full quote and accept it here, no login needed:\n${quote.customer_url}`,
    "If anything is unclear, just reply to this email.",
    ["Best regards,", ...sender.filter(Boolean)].join("\n"),
  ].join("\n\n");
}

/** The last look before a customer gets a price: the mail as it will be sent, next to the page it links to. */
export function SendQuoteDialog({ quote, onClose }: { quote: Quote; onClose: () => void }) {
  const company = useCompany();
  const [message, setMessage] = useState(() => letter(quote, company ? [company.signature_name, company.signature_title, company.company_name, company.phone] : []));
  const mailToast = useQuoteMailToast(quote.id);
  const send = useQuoteAction<void>(quote.id, (_, path) => call(client.POST("/api/v1/quotes/{quote_id}/send", { params: { path }, body: { message: message.trim() || null } })), {
    onDone: () => { void mailToast("quote"); onClose(); },
  });
  const offer = quote.offers.find((o) => o.id === quote.selected_offer_id);
  const margin = marginOf(quote.sell_total, quote.cost_total);
  const stop = !quote.contact_email ? "Add the customer's email address or WhatsApp number in the request first." : offer?.needs_review ? `Check the offer from ${offer.partner.company} first. AI read it from their message.` : null;

  return (
    <Dialog open onOpenChange={(open) => !open && !send.isPending && onClose()} size="xl" title={`Send ${quote.ref} to the customer`} description={quote.contact_email ? `To ${quote.contact_name ? `${quote.contact_name}, ` : ""}${showAddress(quote.contact_email)}` : undefined}
      footer={
        <>
          {stop && <p role="alert" className="mr-auto text-sm text-flag-text">{stop}</p>}
          <Button variant="ghost" onClick={onClose}>Not yet</Button>
          <Button variant="primary" disabled={Boolean(stop)} loading={send.isPending} onClick={() => send.mutate()}>Send quote</Button>
        </>
      }>
      <div className="grid gap-x-6 gap-y-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-3">
          {margin?.level === "loss" && <p className="rounded-sm bg-over-soft px-3 py-2 text-sm font-medium text-over">This price is {fmtMoney(Math.abs(margin.amount), quote.sell_currency)} below the vendor's cost.</p>}
          <Field label="Message" hint="Sent exactly as written here. If you take the link out, it is added at the end."><Textarea rows={14} value={message} onChange={(e) => setMessage(e.target.value)} /></Field>
        </div>
        <section aria-label="What the customer sees" className="self-start">
          <h3 className="mb-1.5 font-sans text-sm font-medium">On their page</h3>
          <div className="rounded-md bg-sunken p-5">
            <p className="font-head text-lg leading-tight">{company?.company_name}</p>
            <p className="mt-2 text-sm text-muted">Quote {quote.ref}{quote.valid_until ? `, valid until ${fmtDate(quote.valid_until)}` : ""}</p>
            {(quote.origin || quote.destination) && <p className="mt-1 flex font-medium"><Route from={quote.origin} to={quote.destination} mode={quote.mode} /></p>}
            <dl className="mt-3 space-y-1 border-t border-line pt-3 text-sm">
              {quote.sell_lines.map((l, i) => <div key={i} className="flex justify-between gap-3"><dt className="min-w-0 break-words">{l.label}</dt><dd className="num shrink-0">{fmtMoney(l.amount, quote.sell_currency)}</dd></div>)}
              <div className="flex items-baseline justify-between gap-3 border-t border-edge pt-2"><dt className="font-medium">Total</dt><dd className="num font-head text-xl">{fmtMoney(quote.sell_total, quote.sell_currency)}</dd></div>
            </dl>
            {quote.terms && <p className="mt-3 line-clamp-6 whitespace-pre-wrap text-sm text-muted">{quote.terms}</p>}
          </div>
          <p className="mt-2 text-sm text-muted">Your cost, margin and vendors are never shown.</p>
        </section>
      </div>
    </Dialog>
  );
}
