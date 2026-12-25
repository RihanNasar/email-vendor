/** One set of offer boxes, used by our own team on the phone and by vendors on their link. */
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { fmtDate } from "@/lib/format";
import { Button, Field, Input, LinesEditor, Select, Textarea } from "@/ui";
import { currencyOptions } from "./fields";
import { dayFromNow } from "./time";

export interface OfferDraft {
  currency: string;
  lines: S["ChargeLine"][];
  transit: string;
  free: string;
  validUntil: string;
  carrier: string;
  routing: string;
  notes: string;
}

type Source = Pick<S["PublicOffer"], "currency" | "lines" | "transit_days" | "free_days" | "valid_until" | "carrier" | "routing" | "notes">;
export const draftFrom = (o: Source): OfferDraft => ({
  currency: o.currency, lines: o.lines, transit: o.transit_days?.toString() ?? "", free: o.free_days?.toString() ?? "", validUntil: o.valid_until ?? "",
  carrier: o.carrier ?? "", routing: o.routing ?? "", notes: o.notes ?? "",
});
export const emptyDraft = (currency: string, lines: S["ChargeLine"][]): OfferDraft => ({ currency, lines, transit: "", free: "", validUntil: "", carrier: "", routing: "", notes: "" });

const days = (text: string) => (text ? Number(text) : null);
export const toOffer = (d: OfferDraft): S["PublicOffer"] => ({
  currency: d.currency, lines: d.lines.filter((l) => l.label.trim() || l.amount).map((l) => ({ label: l.label.trim(), amount: l.amount })),
  transit_days: days(d.transit), free_days: days(d.free), valid_until: d.validUntil || null, carrier: d.carrier.trim() || null, routing: d.routing.trim() || null, notes: d.notes.trim() || null,
});

/** The first thing wrong with it, worded for whoever is filling it in. */
export function offerProblem(d: OfferDraft): string | null {
  const lines = toOffer(d).lines;
  const total = lines.reduce((sum, l) => sum + l.amount, 0);
  if (total <= 0) return "Enter at least one amount";
  if (lines.some((l) => !l.label)) return "Say what each charge is for";
  if (Number(d.transit) > 365 || Number(d.free) > 365) return "Days can be 365 at most";
  if (d.validUntil && d.validUntil < dayFromNow(0)) return "The rate can't be valid until a day in the past";
  return null;
}

const QUICK = [7, 14, 30];

export function OfferFields({ draft, onChange, suggestions, supply, disabled }: { draft: OfferDraft; onChange: (patch: Partial<OfferDraft>) => void; suggestions: string[]; supply?: boolean; disabled?: boolean }) {
  const digits = (text: string) => text.replace(/\D/g, "").slice(0, 3);
  return (
    <div className="space-y-5">
      <fieldset disabled={disabled}>
        <legend className="sr-only">Charges</legend>
        <div className="mb-2 flex items-center justify-between gap-3">
          <span className="text-sm font-medium">Charges</span>
          <label className="flex items-center gap-2 text-sm">Currency
            <Select value={draft.currency} onChange={(e) => onChange({ currency: e.target.value })} className="w-24">{currencyOptions(draft.currency).map((c) => <option key={c}>{c}</option>)}</Select>
          </label>
        </div>
        <LinesEditor lines={draft.lines} onChange={(lines) => onChange({ lines })} currency={draft.currency} suggestions={suggestions} disabled={disabled} />
      </fieldset>
      <fieldset className="grid grid-cols-2 gap-x-4 gap-y-4 border-t border-line pt-4 md:grid-cols-4">
        <legend className="float-left w-full pb-3 text-sm text-muted">Good to know, all optional</legend>
        <Field label={supply ? "Lead time, days" : "Transit days"}><Input className="num" inputMode="numeric" value={draft.transit} onChange={(e) => onChange({ transit: digits(e.target.value) })} disabled={disabled} /></Field>
        {!supply && <Field label="Free days"><Input className="num" inputMode="numeric" value={draft.free} onChange={(e) => onChange({ free: digits(e.target.value) })} disabled={disabled} /></Field>}
        <div className={cn("col-span-2", supply && "md:col-span-3")}>
          <Field label={supply ? "Price valid until" : "Rate valid until"}><Input type="date" min={dayFromNow(0)} value={draft.validUntil} onChange={(e) => onChange({ validUntil: e.target.value })} disabled={disabled} /></Field>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {QUICK.map((n) => { const day = dayFromNow(n); return <Button key={n} size="sm" disabled={disabled} aria-label={`Valid for ${n} days, until ${fmtDate(day)}`} aria-pressed={draft.validUntil === day} className={draft.validUntil === day ? "border-action bg-action-soft text-action" : undefined} onClick={() => onChange({ validUntil: day })}>{n} days</Button>; })}
          </div>
        </div>
      </fieldset>
      <div className="grid gap-x-4 gap-y-4 sm:grid-cols-2">
        {!supply && <Field label="Carrier"><Input value={draft.carrier} maxLength={255} placeholder="Line, airline or truck fleet" onChange={(e) => onChange({ carrier: e.target.value })} disabled={disabled} /></Field>}
        {!supply && <Field label="Routing"><Input value={draft.routing} maxLength={255} placeholder="Direct, or via which port" onChange={(e) => onChange({ routing: e.target.value })} disabled={disabled} /></Field>}
        <Field label="Notes" className="sm:col-span-2"><Textarea rows={3} maxLength={5000} value={draft.notes} placeholder={supply ? "What is not included, stock, delivery terms" : "What is not included, conditions, sailing dates"} onChange={(e) => onChange({ notes: e.target.value })} disabled={disabled} /></Field>
      </div>
    </div>
  );
}
