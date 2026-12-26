import { useState } from "react";
import { Trash2 } from "lucide-react";
import { call, client } from "@/api/client";
import { useCompany, usePartners } from "@/api/hooks";
import { Button, Dialog, Field, Select } from "@/ui";
import { chargeSuggestions, startingLines } from "./charges";
import { type Offer, type Quote, useQuoteAction } from "./hooks";
import { draftFrom, emptyDraft, OfferFields, offerProblem, toOffer } from "./offer-fields";

/** Type in a price a vendor gave by phone, correct one, or check one AI read from an email. */
export function OfferDialog({ quote, offer, onClose }: { quote: Quote; offer?: Offer; onClose: () => void }) {
  const base = useCompany()?.base_currency ?? quote.base_currency;
  const partners = usePartners({ active: true, limit: 500 }).data?.items ?? [];
  const [partnerId, setPartnerId] = useState(offer ? String(offer.partner.id) : "");
  const [draft, setDraft] = useState(() => (offer ? draftFrom(offer) : emptyDraft(base, startingLines(quote))));
  const [tried, setTried] = useState(false);
  const checking = Boolean(offer?.needs_review);
  const problem = !partnerId ? "Choose which vendor this is from" : offerProblem(draft);

  const save = useQuoteAction<void>(quote.id, (_, path) => offer
    ? call(client.PATCH("/api/v1/quotes/{quote_id}/offers/{offer_id}", { params: { path: { ...path, offer_id: offer.id } }, body: toOffer(draft) }))
    : call(client.POST("/api/v1/quotes/{quote_id}/offers", { params: { path }, body: { ...toOffer(draft), partner_id: Number(partnerId) } })),
  { success: checking ? "Offer checked" : offer ? "Offer saved" : "Offer added", onDone: onClose });
  const remove = useQuoteAction<void>(quote.id, (_, path) => call(client.DELETE("/api/v1/quotes/{quote_id}/offers/{offer_id}", { params: { path: { ...path, offer_id: offer!.id } } })), { success: "Offer removed", onDone: onClose });
  const [confirming, setConfirming] = useState(false);

  const has = quote.offers.find((o) => String(o.partner.id) === partnerId);
  const asked = new Set(quote.rate_requests.map((r) => r.partner.id));
  const first = partners.filter((p) => asked.has(p.id)), rest = partners.filter((p) => !asked.has(p.id));

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()} size="lg"
      title={offer ? `${checking ? "Check the offer from" : "Offer from"} ${offer.partner.company}` : "Add an offer by hand"}
      description={checking ? "AI read this from their email. Compare it with what they wrote, then save." : offer ? undefined : "For prices you got by phone or in a chat."}
      footer={
        <>
          {offer && (confirming
            ? <span className="mr-auto flex items-center gap-2"><Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate()}>Yes, remove it</Button><Button variant="ghost" onClick={() => setConfirming(false)}>Keep it</Button></span>
            : <Button variant="ghost" className="mr-auto text-over" icon={<Trash2 className="size-4" />} onClick={() => setConfirming(true)}>Remove</Button>)}
          {tried && problem && <p role="alert" className="text-sm text-over">{problem}</p>}
          <Button variant="primary" loading={save.isPending} onClick={() => { setTried(true); if (!problem) save.mutate(); }}>{checking ? "This is right, save" : offer ? "Save offer" : "Add offer"}</Button>
        </>
      }>
      <div className="space-y-5">
        {checking && offer?.evidence && (
          <figure className="border-l-2 border-dashed border-edge pl-3">
            <figcaption className="text-sm text-muted">What they wrote</figcaption>
            <blockquote className="mt-0.5 whitespace-pre-wrap text-md">{offer.evidence}</blockquote>
          </figure>
        )}
        {!offer && (
          <Field label="Vendor" hint={has ? `This replaces the offer you already have from ${has.partner.company}.` : undefined}>
            <Select value={partnerId} onChange={(e) => setPartnerId(e.target.value)}>
              <option value="">Choose a vendor</option>
              {first.length > 0 && <optgroup label="Asked for this quote">{first.map((p) => <option key={p.id} value={p.id}>{p.company}</option>)}</optgroup>}
              {first.length > 0 ? <optgroup label="Others">{rest.map((p) => <option key={p.id} value={p.id}>{p.company}</option>)}</optgroup> : rest.map((p) => <option key={p.id} value={p.id}>{p.company}</option>)}
            </Select>
          </Field>
        )}
        <OfferFields draft={draft} onChange={(patch) => setDraft((d) => ({ ...d, ...patch }))} suggestions={chargeSuggestions(quote)} supply={quote.kind === "supply"} />
      </div>
    </Dialog>
  );
}
