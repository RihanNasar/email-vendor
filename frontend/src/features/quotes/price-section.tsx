import { useEffect, useState } from "react";
import { Eye, Pencil, Send } from "lucide-react";
import { call, client } from "@/api/client";
import { useCompany } from "@/api/hooks";
import { daysUntil, fmtDate, fmtDateTime, fmtMoney } from "@/lib/format";
import { Button, CopyButton, Dialog, Empty, Panel, Tag } from "@/ui";
import { QuoteDocument } from "@/features/portal/quote-document";
import { isClosed, type Quote, useQuoteAction } from "./hooks";
import { MarginPanel } from "./margin-panel";
import { PriceForm } from "./price-form";
import { type Context, type PriceDraft, priceProblem, savedPrice, startPrice, toPriceIn } from "./price-state";
import { SendQuoteDialog } from "./send-dialog";

/** `chosen` is the offer picked in the comparison; `null` means priced without a vendor. */
export function PriceSection({ quote, editable, chosen, building, setBuilding }: { quote: Quote; editable: boolean; chosen: number | null; building: boolean; setBuilding: (on: boolean) => void }) {
  const company = useCompany();
  const ctx: Context = { rates: company?.exchange_rates ?? {}, base: company?.base_currency ?? quote.base_currency, validDays: company?.quote_valid_days ?? 14 };
  const offer = quote.offers.find((o) => o.id === chosen);
  const priced = quote.sell_total != null;
  const [draft, setDraft] = useState<PriceDraft | null>(null);
  // Holds the quote as the server answered, so the letter never quotes the price from before the save.
  const [sending, setSending] = useState<Quote | null>(null);
  const [preview, setPreview] = useState(false);
  const [tried, setTried] = useState(false);

  // Building starts when an offer is chosen or the price is reopened, and starts over for another offer.
  const wanted = building && company ? `${chosen}` : null;
  const [builtFor, setBuiltFor] = useState<string | null>(null);
  if (wanted !== builtFor) {
    setBuiltFor(wanted);
    setTried(false);
    setDraft(wanted == null ? null : priced && chosen === quote.selected_offer_id ? savedPrice(quote, ctx) : startPrice(quote, offer, ctx));
  }

  const save = useQuoteAction<"stay" | "send">(quote.id, (_, path) => call(client.PUT("/api/v1/quotes/{quote_id}/price", { params: { path }, body: toPriceIn(draft!) })), {
    success: (_, then) => (then === "stay" ? "Price saved. Nothing was sent." : undefined),
    onDone: (saved, then) => { setBuilding(false); if (then === "send") setSending(saved); },
  });
  const problem = draft && priceProblem(draft);
  const submit = (then: "stay" | "send") => {
    setTried(true);
    if (!problem) save.mutate(then);
  };

  // Leaving the page with an unsaved price is almost always a slip.
  const unsaved = Boolean(draft?.dirty && draft.rows.some((r) => r.amount));
  useEffect(() => {
    if (!unsaved) return;
    const stop = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", stop);
    return () => window.removeEventListener("beforeunload", stop);
  }, [unsaved]);

  const sendDialog = sending && <SendQuoteDialog quote={sending} onClose={() => setSending(null)} />;

  if (draft)
    return (
      <Panel title="Your price" actions={<span className="text-sm text-muted">{offer ? `Based on ${offer.partner.company}` : "Without a vendor offer"}</span>}>
        {quote.sent_at && <p className="mb-4 rounded-sm bg-flag-soft px-3 py-2 text-sm text-flag-text">The customer already has a price. If you save a different one, their link stops working until you send the new price.</p>}
        <PriceForm draft={draft} offer={offer} ctx={ctx} onChange={setDraft} />
        {tried && problem && <p role="alert" className="mt-3 text-sm text-over">{problem}</p>}
        <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4">
          <Button variant="primary" icon={<Send className="size-4" />} loading={save.isPending && save.variables === "send"} disabled={save.isPending || offer?.needs_review} onClick={() => submit("send")}>Save and preview</Button>
          <Button loading={save.isPending && save.variables === "stay"} disabled={save.isPending} onClick={() => submit("stay")}>Save price</Button>
          <Button variant="ghost" disabled={save.isPending} onClick={() => setBuilding(false)}>Cancel</Button>
          {offer?.needs_review && <p className="text-sm text-flag-text">Check this vendor's offer before you send a price built on it.</p>}
        </div>
        {sendDialog}
      </Panel>
    );

  if (!priced)
    return (
      <Panel title="Your price">
        <Empty title={quote.offers.length ? "Choose an offer to price from" : "Nothing to price from yet"} className="py-6"
          action={editable && <Button onClick={() => setBuilding(true)}>Price without an offer</Button>}>
          {quote.offers.length ? "Pick one in the comparison above. Its charges are copied here with your markup added." : "Your price is built from a vendor's offer. You can also set one yourself, for work you do in house."}
        </Empty>
      </Panel>
    );

  const selected = quote.offers.find((o) => o.id === quote.selected_offer_id);
  const expired = !isClosed(quote) && quote.valid_until != null && daysUntil(quote.valid_until) < 0;
  return (
    <Panel title="Your price" actions={editable && <Button size="sm" icon={<Pencil className="size-3.5" />} onClick={() => setBuilding(true)}>{expired ? "Renew the price" : "Change the price"}</Button>}>
      <div className="grid gap-x-8 gap-y-4 lg:grid-cols-[minmax(0,1fr)_260px]">
        <div>
          <dl className="divide-y divide-line">
            {quote.sell_lines.map((l, i) => <div key={i} className="flex justify-between gap-4 py-2"><dt className="min-w-0 break-words">{l.label}</dt><dd className="num shrink-0">{fmtMoney(l.amount, quote.sell_currency)}</dd></div>)}
            <div className="flex items-baseline justify-between gap-4 border-t !border-edge pt-2.5"><dt className="font-medium">Total</dt><dd className="num font-head text-2xl">{fmtMoney(quote.sell_total, quote.sell_currency)}</dd></div>
          </dl>
          <p className="mt-3 text-sm text-muted">
            {selected ? `Built on ${selected.partner.company}. ` : ""}
            {quote.valid_until ? <span className={expired ? "font-medium text-over" : undefined}>{expired ? "Expired" : "Valid until"} {fmtDate(quote.valid_until)}.</span> : "No end date."}
          </p>
          {quote.terms && <p className="mt-2 whitespace-pre-wrap text-sm text-muted">{quote.terms}</p>}
        </div>
        <MarginPanel sell={quote.sell_total} cost={quote.cost_total} currency={quote.sell_currency} />
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-line pt-4">
        {editable && (quote.sent_at ? <Button icon={<Send className="size-4" />} onClick={() => setSending(quote)}>Send again</Button>
          : <Button variant={quote.drafts.some((d) => d.kind === "quote") ? "secondary" : "primary"} icon={<Send className="size-4" />} onClick={() => setSending(quote)}>Send to customer</Button>)}
        {quote.sent_at ? (
          <>
            <CopyButton text={quote.customer_url}>Copy customer link</CopyButton>
            <Button size="sm" variant="ghost" icon={<Eye className="size-4" />} onClick={() => setPreview(true)}>See what they see</Button>
            <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-muted">Sent {fmtDateTime(quote.sent_at)} {quote.viewed_at ? <Tag tone="transit">Opened {fmtDateTime(quote.viewed_at)}</Tag> : !isClosed(quote) && <Tag>Not opened yet</Tag>}</span>
          </>
        ) : <span className="text-sm text-muted">Not sent. The customer cannot see it yet.</span>}
      </div>
      {sendDialog}
      {/* Their page, drawn here: opening the real link would count as the customer reading it. */}
      <Dialog open={preview} onOpenChange={setPreview} size="lg" title={`Quote ${quote.ref} as the customer sees it`}>
        <QuoteDocument quote={{ ...quote, cargo: quote, currency: quote.sell_currency, lines: quote.sell_lines, total: quote.sell_total!, transit_days: selected?.transit_days ?? null }} />
      </Dialog>
    </Panel>
  );
}
