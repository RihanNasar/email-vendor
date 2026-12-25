import { useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Trash2 } from "lucide-react";
import { fmtDate, fmtMoney } from "@/lib/format";
import { Button, Field, IconButton, Input, Segmented, Select, Textarea } from "@/ui";
import { currencyOptions } from "./fields";
import type { Offer } from "./hooks";
import { MarginPanel } from "./margin-panel";
import { missingRates, sumLines } from "./money";
import { type Context, costIn, type PriceDraft, type PriceRow, reprice } from "./price-state";
import { dayFromNow } from "./time";

const toNumber = (text: string) => Number(text.replace(/,/g, ""));

/** A number box that keeps what is being typed ("12.") until it is left. */
function NumberInput({ value, onChange, ...props }: { value: number; onChange: (n: number) => void; "aria-label"?: string; id?: string; className?: string }) {
  const [typing, setTyping] = useState<string | null>(null);
  return (
    <Input {...props} inputMode="decimal" value={typing ?? (value ? String(value) : "")} placeholder="0"
      onChange={(e) => { const text = e.target.value.replace(/[^\d.,-]/g, ""); setTyping(text); const n = toNumber(text); if (Number.isFinite(n)) onChange(n); }}
      onBlur={() => setTyping(null)} />
  );
}

export function PriceForm({ draft, offer, ctx, onChange }: { draft: PriceDraft; offer?: Offer; ctx: Context; onChange: (draft: PriceDraft) => void }) {
  const cost = costIn(offer, draft.currency, ctx);
  const noRate = offer && cost == null ? missingRates([offer.currency, draft.currency], ctx.rates, ctx.base) : [];
  const total = sumLines(draft.rows);
  const setRow = (index: number, patch: Partial<PriceRow>) => onChange({ ...draft, dirty: true, byHand: draft.byHand || patch.amount != null, rows: draft.rows.map((r, i) => (i === index ? { ...r, ...patch } : r)) });
  const markup = (patch: Partial<PriceDraft["markup"]>) => onChange(reprice(draft, offer, { markup: { ...draft.markup, ...patch } }, ctx));
  const outlives = offer?.valid_until && draft.validUntil > offer.valid_until;

  return (
    <div className="space-y-4">
      {noRate.length > 0 && (
        <div className="rounded-sm bg-flag-soft px-3 py-2 text-sm text-flag-text">
          There is no exchange rate for {noRate.join(" or ")}, so the cost can't be shown in {draft.currency}. <Link to="/settings/company" className="font-medium underline underline-offset-2">Add the rate in settings</Link>
          {offer && draft.currency !== offer.currency && <>, or <button type="button" className="font-medium underline underline-offset-2" onClick={() => onChange(reprice(draft, offer, { currency: offer.currency }, ctx))}>price in {offer.currency}</button></>}.
        </div>
      )}
      <div className="flex flex-wrap items-end gap-x-4 gap-y-3">
        <Field label="Currency"><Select value={draft.currency} onChange={(e) => onChange(reprice(draft, offer, { currency: e.target.value }, ctx))} className="w-24">{currencyOptions(draft.currency, ctx.base, offer?.currency).map((c) => <option key={c}>{c}</option>)}</Select></Field>
        {offer && cost != null && (
          <div className="flex items-end gap-2">
            <Field label="Add on top of cost"><NumberInput className="num w-24 text-right" value={draft.markup.value} onChange={(value) => markup({ value })} /></Field>
            <Segmented label="How the markup is counted" value={draft.markup.type} onChange={(type) => {
              // Same money, counted the other way, so switching does not move the price.
              const value = type === draft.markup.type ? draft.markup.value : type === "fixed" ? Math.round(cost * draft.markup.value) / 100 : Math.round((draft.markup.value / (cost || 1)) * 10000) / 100;
              markup({ type, value });
            }} options={[{ value: "percent", label: "%" }, { value: "fixed", label: draft.currency }]} />
          </div>
        )}
        {draft.byHand && offer && cost != null && <p className="flex min-h-9 items-center gap-2 text-sm text-muted">Changed by hand. <Button size="sm" variant="ghost" onClick={() => onChange(reprice(draft, offer, {}, ctx))}>Work it out again</Button></p>}
      </div>

      <div className="grid gap-x-8 gap-y-4 lg:grid-cols-[minmax(0,1fr)_240px]">
        <div>
          <div className="flex gap-2 border-b border-line pb-1.5 text-sm text-muted" aria-hidden>
            <span className="flex-1">Charge</span>{offer && <span className="hidden w-24 text-right sm:block">Cost</span>}<span className="w-28 pr-2.5 text-right">Your price</span><span className="w-9" />
          </div>
          <ul className="mt-2 space-y-2">
            {draft.rows.map((r, i) => (
              <li key={i} className="flex flex-wrap items-center gap-x-2">
                <Input className="min-w-0 flex-1" value={r.label} aria-label={`Charge ${i + 1}`} placeholder="Charge the customer sees" onChange={(e) => setRow(i, { label: e.target.value })} />
                {offer && <span className="num hidden w-24 truncate text-right text-sm text-muted sm:block">{r.cost == null ? "" : r.cost.toLocaleString("en-US", { maximumFractionDigits: 2 })}</span>}
                <NumberInput className="num w-28 text-right" aria-label={`Your price for ${r.label || `charge ${i + 1}`} in ${draft.currency}`} value={r.amount} onChange={(amount) => setRow(i, { amount })} />
                <IconButton label="Remove this charge" disabled={draft.rows.length === 1} onClick={() => onChange({ ...draft, dirty: true, byHand: true, rows: draft.rows.filter((_, j) => j !== i) })}><Trash2 /></IconButton>
                {offer && r.cost != null && <span className="num basis-full text-sm text-muted sm:hidden">Costs {fmtMoney(r.cost, draft.currency)}</span>}
              </li>
            ))}
          </ul>
          <Button size="sm" variant="ghost" className="-ml-2 mt-2" icon={<Plus className="size-4" />} onClick={() => onChange({ ...draft, dirty: true, byHand: true, rows: [...draft.rows, { label: "", amount: 0, cost: null }] })}>Add a charge</Button>
          <p className="mt-2 flex items-baseline justify-between border-t border-edge pt-2.5"><span className="font-medium">Customer pays</span><span className="num font-head text-2xl font-semibold">{fmtMoney(total, draft.currency)}</span></p>
        </div>
        <MarginPanel sell={total} cost={cost} currency={draft.currency} unknown={noRate.length ? "The margin shows once the exchange rate is known." : undefined} />
      </div>

      <div className="grid gap-x-4 gap-y-3 border-t border-line pt-4 sm:grid-cols-[200px_minmax(0,1fr)]">
        <Field label="Valid until" error={draft.validUntil && draft.validUntil < dayFromNow(0) ? "This date has passed" : undefined}
          hint={outlives ? <span className="text-flag-text">The vendor's rate ends {fmtDate(offer.valid_until)}, before this.</span> : undefined}>
          <Input type="date" min={dayFromNow(0)} value={draft.validUntil} onChange={(e) => onChange({ ...draft, dirty: true, validUntil: e.target.value })} />
        </Field>
        <Field label="Terms" optional><Textarea rows={2} value={draft.terms} placeholder="What is not included, payment terms, conditions" onChange={(e) => onChange({ ...draft, dirty: true, terms: e.target.value })} /></Field>
      </div>
    </div>
  );
}
