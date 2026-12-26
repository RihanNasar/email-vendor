import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { call, client, type S } from "@/api/client";
import { keys, useAction, useCustomers, useMe } from "@/api/hooks";
import { MODE } from "@/lib/labels";
import { Button, Dialog, Field, Input, Segmented, Select, Textarea } from "@/ui";
import { cleanItems, emptyItem, ItemsEditor } from "./items-editor";

type Way = "paste" | "hand";
type Kind = S["QuoteIn"]["kind"];
const DRAFT = "fp-new-quote";
const EMAIL = /^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$/;

const blank = {
  kind: "freight" as Kind, customer_id: "", contact_name: "", contact_email: "", origin: "", destination: "", mode: "" as "" | keyof typeof MODE,
  commodity: "", equipment: "", packages: "", weight_kg: "", volume_cbm: "", ready_on: "", incoterm: "", hs_code: "", items: [emptyItem],
};

const EXAMPLE = "Paste the whole message. For example:\n\nHi, need a price for 2x40HC ceramic tiles, Foshan to Jeddah, ready around 20 March, approx 48 tons, FOB. Thanks, Omar";

export function NewQuoteDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const [way, setWay] = useState<Way>("paste");
  const [text, setText] = useState(() => sessionStorage.getItem(DRAFT) ?? "");
  const [form, setForm] = useState(blank);
  const [tried, setTried] = useState(false);
  const navigate = useNavigate();
  const supply = form.kind === "supply";
  const ai = useMe().data?.ai_enabled;
  const customers = useCustomers({ limit: 200 }).data?.items ?? [];
  const patch = (p: Partial<typeof blank>) => setForm((f) => ({ ...f, ...p }));
  const write = (value: string) => { setText(value); sessionStorage.setItem(DRAFT, value); };

  const opened = (quote: S["QuoteOut"]) => {
    sessionStorage.removeItem(DRAFT);
    setText(""); setForm(blank); setTried(false);
    navigate(`/quotes/${quote.id}`);
  };
  const contact = { contact_name: form.contact_name.trim() || null, contact_email: form.contact_email.trim() || null };
  const read = useAction<void, S["QuoteOut"]>({
    run: () => call(client.POST("/api/v1/quotes/from-text", { body: { text: text.trim(), ...contact } })),
    refresh: [keys.quotes], onDone: opened,
  });
  const num = (value: string) => (Number(value.replace(/,/g, "")) > 0 ? Number(value.replace(/,/g, "")) : null);
  const create = useAction<void, S["QuoteOut"]>({
    run: () => call(client.POST("/api/v1/quotes", { body: {
      kind: form.kind, customer_id: form.customer_id ? Number(form.customer_id) : null, ...contact, items: form.kind === "supply" ? cleanItems(form.items) : [], hazardous: false,
      origin: form.origin.trim() || null, destination: form.destination.trim() || null, mode: form.mode || null, commodity: form.commodity.trim() || null,
      equipment: form.equipment.trim() || null, packages: form.packages.trim() || null, weight_kg: num(form.weight_kg), volume_cbm: num(form.volume_cbm),
      ready_on: (!supply && form.ready_on) || null, incoterm: form.incoterm.trim() || null, hs_code: form.hs_code.trim() || null,
    } })),
    refresh: [keys.quotes], onDone: opened,
  });

  const emailError = tried && form.contact_email && !EMAIL.test(form.contact_email.trim()) ? "This does not look like an email address" : undefined;
  const nothing = way === "paste" ? text.trim().length < 5
    : form.kind === "supply" ? !cleanItems(form.items).length : ![form.origin, form.destination, form.commodity].some((v) => v.trim());
  const submit = () => {
    setTried(true);
    if (nothing || (form.contact_email && !EMAIL.test(form.contact_email.trim()))) return;
    if (way === "paste") read.mutate(); else create.mutate();
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange} size="lg" title="New quote"
      footer={<><Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant="primary" loading={read.isPending || create.isPending} onClick={submit}>{way === "paste" ? "Read and create" : "Create quote"}</Button></>}>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); submit(); }}
        onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); submit(); } }}>
        <Segmented label="How to start" value={way} onChange={(v) => { setWay(v); setTried(false); }} options={[{ value: "paste", label: "Paste a message" }, { value: "hand", label: "Fill in by hand" }]} />

        {way === "paste" ? (
          <Field label="Message, call notes or forwarded mail" error={tried && nothing ? "Paste or type the request first" : undefined}
            hint={ai === false ? "No AI key is set, so only the clearest details are picked up. You can fill in the rest after." : "We read out the route, cargo and dates. Everything read this way is marked until you check it."}>
            <Textarea rows={9} autoFocus value={text} placeholder={EXAMPLE} onChange={(e) => write(e.target.value)} />
          </Field>
        ) : (
          <>
            <Segmented label="Kind of quote" value={form.kind} onChange={(kind) => patch({ kind })} options={[{ value: "freight", label: "Freight" }, { value: "customs", label: "Customs clearance" }, { value: "supply", label: "Goods" }]} />
            {supply && (
              <fieldset>
                <legend className="mb-1.5 text-sm font-medium">Items</legend>
                <ItemsEditor items={form.items} onChange={(items) => patch({ items })} />
              </fieldset>
            )}
            <div className="grid gap-x-4 gap-y-3 sm:grid-cols-2">
              <Field label="From"><Input value={form.origin} placeholder={form.kind === "customs" ? "Country or port of export" : "City, port or airport"} onChange={(e) => patch({ origin: e.target.value })} /></Field>
              <Field label={form.kind === "customs" ? "Clear at" : "To"}><Input value={form.destination} placeholder="City, port or airport" onChange={(e) => patch({ destination: e.target.value })} /></Field>
              {!supply && <Field label="Goods"><Input value={form.commodity} placeholder="Ceramic tiles" onChange={(e) => patch({ commodity: e.target.value })} /></Field>}
              {form.kind === "customs"
                ? <Field label="HS code" optional><Input value={form.hs_code} onChange={(e) => patch({ hs_code: e.target.value })} /></Field>
                : <Field label="Mode" optional><Select value={form.mode} onChange={(e) => patch({ mode: e.target.value as typeof form.mode })}><option value="">Not decided</option>{Object.entries(MODE).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select></Field>}
            </div>
            {!supply && (
              <div className="grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-4">
                <Field label="Equipment" optional><Input value={form.equipment} placeholder="2x40HC" onChange={(e) => patch({ equipment: e.target.value })} /></Field>
                <Field label="Packages" optional><Input value={form.packages} placeholder="18 pallets" onChange={(e) => patch({ packages: e.target.value })} /></Field>
                <Field label="Weight, kg" optional><Input className="num" inputMode="decimal" value={form.weight_kg} onChange={(e) => patch({ weight_kg: e.target.value.replace(/[^\d.,]/g, "") })} /></Field>
                <Field label="Volume, cbm" optional><Input className="num" inputMode="decimal" value={form.volume_cbm} onChange={(e) => patch({ volume_cbm: e.target.value.replace(/[^\d.,]/g, "") })} /></Field>
              </div>
            )}
            <div className="grid grid-cols-2 gap-x-4 gap-y-3">
              {!supply && <Field label="Ready on" optional><Input type="date" value={form.ready_on} onChange={(e) => patch({ ready_on: e.target.value })} /></Field>}
              <Field label="Incoterm" optional><Input value={form.incoterm} placeholder="FOB" onChange={(e) => patch({ incoterm: e.target.value })} /></Field>
            </div>
            {tried && nothing && <p role="alert" className="text-sm text-over">{supply ? "Add at least one item" : "Fill in the route or the goods, so vendors know what to price"}</p>}
          </>
        )}

        <div className="grid gap-x-4 gap-y-3 border-t border-line pt-4 sm:grid-cols-2">
          {way === "hand" && customers.length > 0 && (
            <Field label="Customer" optional className="sm:col-span-2">
              <Select value={form.customer_id} onChange={(e) => {
                const c = customers.find((x) => String(x.id) === e.target.value);
                patch({ customer_id: e.target.value, ...(c ? { contact_name: c.contact_name ?? "", contact_email: c.email ?? "" } : {}) });
              }}>
                <option value="">New, or found from the email address</option>
                {customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </Select>
            </Field>
          )}
          <Field label="Contact name" optional><Input value={form.contact_name} autoComplete="off" onChange={(e) => patch({ contact_name: e.target.value })} /></Field>
          <Field label="Contact email" optional error={emailError}><Input type="email" value={form.contact_email} autoComplete="off" onChange={(e) => patch({ contact_email: e.target.value })} /></Field>
        </div>
        <button type="submit" className="sr-only" tabIndex={-1} aria-hidden>Create</button>
      </form>
    </Dialog>
  );
}
