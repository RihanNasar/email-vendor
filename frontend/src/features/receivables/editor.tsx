import { useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Send, X } from "lucide-react";
import type { S } from "@/api/client";
import { useCan } from "@/api/hooks";
import { UnsavedGuard } from "@/features/settings/use-unsaved";
import { readAddress, typeAddress } from "@/lib/address";
import { fmtMoney } from "@/lib/format";
import { CURRENCIES } from "@/lib/labels";
import { Button, Confirm, Field, Fold, IconButton, Input, Select, Textarea } from "@/ui";
import { useBillActions, type Bill } from "./data";
import { Profit } from "./lines";

interface Line { label: string; amount: string }
const number = (text: string) => (text.trim() ? Number(text.replace(/[,\s]/g, "")) : NaN);
const toForm = (b: Bill) => ({
  lines: b.lines.map((l): Line => ({ label: l.label, amount: String(l.amount) })), currency: b.currency, tax_pct: String(b.tax_pct), due_on: b.due_on ?? "",
  bill_to: b.bill_to ?? "", contact_name: b.contact_name ?? "", contact_email: typeAddress(b.contact_email ?? ""), reference: b.reference ?? "", note: b.note ?? "",
});

/** Everything on one page, in the order it is checked: what is charged, what was forgotten, who gets it. */
export function BillEditor({ bill, onGone }: { bill: Bill; onGone: () => void }) {
  const [form, setForm] = useState(() => toForm(bill)), [tried, setTried] = useState(false), [dropping, setDropping] = useState(false);
  const actions = useBillActions(bill.id), manage = useCan("manage");
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));
  const line = (i: number, patch: Partial<Line>) => set({ lines: form.lines.map((l, j) => (j === i ? { ...l, ...patch } : l)) });
  const dirty = JSON.stringify(form) !== JSON.stringify(toForm(bill));
  const amounts = form.lines.map((l) => number(l.amount)), badLine = amounts.some((n) => !Number.isFinite(n)), tax = number(form.tax_pct || "0");
  const subtotal = amounts.reduce((a, n) => a + (Number.isFinite(n) ? n : 0), 0), total = subtotal + Math.round(subtotal * (tax || 0)) / 100;
  const to = readAddress(form.contact_email), badTo = !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(to);
  const body = (): S["CustomerInvoicePatch"] => ({
    lines: form.lines.map((l) => ({ label: l.label.trim() || "Charge", amount: number(l.amount) })), currency: form.currency, tax_pct: tax, due_on: form.due_on || null,
    bill_to: form.bill_to.trim() || null, contact_name: form.contact_name.trim() || null, contact_email: badTo ? null : to, reference: form.reference.trim() || null, note: form.note.trim() || null,
  });
  const problem = !form.lines.length ? "Add at least one line" : badLine ? "One of the amounts is not a number" : !(tax >= 0 && tax <= 100) ? "The tax is a percentage from 0 to 100" : total <= 0 ? "The total has to be more than zero" : !form.bill_to.trim() ? "Fill in who it is for" : badTo ? "Fill in where to send it" : null;
  const busy = actions.save.isPending || actions.send.isPending;
  const save = (then?: () => void) => actions.save.mutate(body(), { onSuccess: (next) => { setForm(toForm(next)); then?.(); } });
  const charged = new Set(form.lines.map((l) => l.label.toLowerCase().replace(/\W/g, "")));
  const extras = bill.extras.filter((x) => !charged.has(x.label.toLowerCase().replace(/\W/g, "")));
  return (
    <>
      <UnsavedGuard when={dirty} />
      <div className="mx-auto w-full max-w-[860px] flex-1 space-y-8 px-5 py-5 md:px-8">
        {bill.settings_missing.length > 0 && <p role="alert" className="rounded-md bg-flag-soft px-5 py-4 text-flag-text">Before the first invoice can go out, it needs {bill.settings_missing.join(" and ")}. {manage ? <Link to="/settings/company" className="link">Fill it in under Settings, Company</Link> : "Ask an owner or admin to fill it in under Settings, Company."}</p>}
        <section aria-label="Charges">
          <ul className="space-y-2">{form.lines.map((l, i) => (
            <li key={i} className="flex items-center gap-2">
              <Input aria-label={`Line ${i + 1}, what for`} value={l.label} maxLength={200} onChange={(e) => line(i, { label: e.target.value })} className="min-w-0 flex-1" />
              <Input aria-label={`Line ${i + 1}, amount`} aria-invalid={tried && !Number.isFinite(amounts[i]) ? true : undefined} inputMode="decimal" value={l.amount} onChange={(e) => line(i, { amount: e.target.value })} className="num w-28 text-right sm:w-36" />
              <IconButton label={`Remove line ${i + 1}`} onClick={() => set({ lines: form.lines.filter((_, j) => j !== i) })}><X /></IconButton>
            </li>
          ))}</ul>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
            <Button size="sm" icon={<Plus className="size-4" />} onClick={() => set({ lines: [...form.lines, { label: "", amount: "" }] })}>Add a line</Button>
            <p className="num pr-11 text-right"><span className="text-sm text-muted">{tax > 0 && `${fmtMoney(subtotal, form.currency, { cents: true })} and ${tax}% ${bill.tax_label}. `}</span><span className="font-head text-xl">{fmtMoney(total, form.currency, { cents: true })}</span></p>
          </div>
        </section>
        {extras.length > 0 && (
          <section aria-label="Not charged on yet" className="rounded-md bg-flag-soft px-5 py-4">
            <h3 className="font-head text-lg text-flag-text">This job cost more than the price covers</h3>
            <ul className="mt-2 divide-y divide-flag-text/15">{extras.map((x) => (
              <li key={x.label} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2.5"><div className="min-w-0 flex-1 basis-52"><p className="font-medium">{x.label}{x.amount != null && <span className="num">, {fmtMoney(x.amount, bill.currency, { cents: true })}</span>}</p><p className="text-sm text-muted">{x.why}</p></div>
                {x.amount != null && <Button size="sm" onClick={() => set({ lines: [...form.lines, { label: x.label, amount: String(x.amount) }] })}>Charge it on</Button>}</li>
            ))}</ul>
          </section>
        )}
        <section aria-label="Who gets it" className="grid gap-4 sm:grid-cols-2">
          <Field label="For" hint="Name, address and tax number, as printed"><Textarea rows={4} value={form.bill_to} onChange={(e) => set({ bill_to: e.target.value })} /></Field>
          <div className="space-y-4">
            <Field label="Email or WhatsApp" error={tried && badTo ? "Enter an email address, or a number with its country code" : undefined}><Input value={form.contact_email} autoComplete="off" onChange={(e) => set({ contact_email: e.target.value })} /></Field>
            <Field label="Contact" optional><Input value={form.contact_name} onChange={(e) => set({ contact_name: e.target.value })} /></Field>
          </div>
        </section>
        <div className="border-t border-line"><Fold title="Terms, tax and references" note={form.due_on ? undefined : bill.payment_terms_days ? `${bill.payment_terms_days} days to pay` : "To pay at once"}>
          <div className="grid gap-4 pb-4 sm:grid-cols-2">
            <Field label="To be paid by" optional hint={`Empty: ${bill.payment_terms_days} days after it goes out`}><Input type="date" value={form.due_on} onChange={(e) => set({ due_on: e.target.value })} /></Field>
            <Field label="Currency"><Select value={form.currency} onChange={(e) => set({ currency: e.target.value })}>{[...new Set([form.currency, ...CURRENCIES])].map((c) => <option key={c}>{c}</option>)}</Select></Field>
            <Field label={`${bill.tax_label}, %`}><Input inputMode="decimal" value={form.tax_pct} onChange={(e) => set({ tax_pct: e.target.value })} /></Field>
            <Field label="Their reference" optional><Input value={form.reference} maxLength={100} onChange={(e) => set({ reference: e.target.value })} /></Field>
            <Field label="Note on the invoice" optional className="sm:col-span-2"><Textarea rows={2} value={form.note} onChange={(e) => set({ note: e.target.value })} /></Field>
          </div>
        </Fold></div>
        {bill.profit && !dirty && <Profit profit={bill.profit} />}
      </div>
      <footer className="sticky bottom-0 mx-auto flex w-full max-w-[860px] flex-wrap items-center gap-2 bg-ground px-5 py-4 md:px-8">
        <Button variant="primary" icon={<Send className="size-4" />} loading={busy} disabled={bill.settings_missing.length > 0} onClick={() => { setTried(true); if (!problem) save(() => actions.send.mutate(null)); }}>Send invoice</Button>
        {dirty && <Button disabled={busy || badLine} onClick={() => save()}>Save draft</Button>}
        <Button variant="ghost" className="ml-auto" onClick={() => setDropping(true)}>Throw away</Button>
        {tried && problem && <p role="alert" className="w-full text-sm text-over">{problem}</p>}
        <p className="w-full text-sm text-muted">It gets its number when you send it. After that it cannot be changed, only cancelled.</p>
      </footer>
      <Confirm open={dropping} onOpenChange={setDropping} title="Throw this draft away?" action="Throw away" pending={actions.drop.isPending} onConfirm={() => actions.drop.mutate(undefined, { onSuccess: onGone })}>It is not prepared again by itself. You can always make a new one from the shipment.</Confirm>
    </>
  );
}
