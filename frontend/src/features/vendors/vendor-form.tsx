import { useState } from "react";
import { Plus, X } from "lucide-react";
import { ApiError, call, client, type S } from "@/api/client";
import { keys, useAction, useCompany } from "@/api/hooks";
import { numberIn, readAddress } from "@/lib/address";
import { CURRENCIES, MODE, PARTNER_KIND } from "@/lib/labels";
import { Button, Checkbox, Field, IconButton, Input, Select, Textarea } from "@/ui";
import { FormDrawer, FormSection } from "./form-drawer";

type Mode = S["PartnerRow"]["modes"][number];
type Values = Required<S["PartnerIn"]>;

const blank = (currency: string): Values => ({
  company: "", email: "", contact_name: "", phone: "", address: "", kind: "forwarder", modes: [], lanes: [], currency, payment_terms_days: null,
  rating: null, preferred: false, active: true, license_number: "", erp_code: "", write_to: "email", license_expires_on: null, insurance_expires_on: null, notes: "",
});

const fromVendor = (v: S["PartnerOut"]): Values => ({
  ...blank(v.currency),
  ...Object.fromEntries(Object.keys(blank(v.currency)).map((k) => [k, v[k as keyof Values] ?? blank(v.currency)[k as keyof Values]])),
  email: numberIn(v.email) ? "" : v.email,
} as Values);

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
const orNull = (v: unknown) => (typeof v === "string" ? v.trim() || null : v);

/** Adds a vendor, or edits `vendor`. Mounted only while open, so it always starts from what is saved. */
export function VendorForm({ vendor, onClose, onSaved }: { vendor?: S["PartnerOut"]; onClose: () => void; onSaved?: (vendor: S["PartnerOut"]) => void }) {
  const base = useCompany()?.base_currency ?? "USD";
  const [start] = useState(() => (vendor ? fromVendor(vendor) : blank(base)));
  const [form, setForm] = useState(start);
  const [tried, setTried] = useState(false);
  const set = (patch: Partial<Values>) => setForm((f) => ({ ...f, ...patch }));

  const save = useAction({
    run: () => {
      const lanes = form.lanes.filter((l) => l.origin?.trim() || l.destination?.trim());
      const values = Object.fromEntries(Object.entries({ ...form, lanes }).map(([k, v]) => [k, orNull(v)])) as unknown as Values;
      if (!vendor) return call(client.POST("/api/v1/partners", { body: values }));
      const changed = Object.fromEntries(Object.entries(values).filter(([k, v]) => !same(v, orNull(start[k as keyof Values]))));
      return call(client.PATCH("/api/v1/partners/{partner_id}", { params: { path: { partner_id: vendor.id } }, body: changed }));
    },
    refresh: [keys.partners],
    success: (v) => (vendor ? "Saved" : `Added ${v.company}`),
    onDone: (v) => { onSaved?.(v); onClose(); },
  });

  const chat = form.write_to === "whatsapp";
  // A trucker with only a phone is a vendor too.
  const noEmail = chat && !(form.email ?? "").trim();
  const errors = {
    phone: chat && !numberIn(readAddress(form.phone ?? "")) ? "Add the number with its country code, like +971" : undefined,
    company: form.company.trim() ? undefined : "Enter the company name",
    email: noEmail ? undefined : !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test((form.email ?? "").trim()) ? "Enter a full email address" : save.error instanceof ApiError && save.error.status === 409 ? save.error.message : undefined,
  };
  const submit = () => {
    setTried(true);
    if (form.company.trim() && !errors.phone && (noEmail || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test((form.email ?? "").trim()))) save.mutate();
  };
  const setLane = (i: number, patch: Partial<S["Lane"]>) => set({ lanes: form.lanes.map((l, j) => (j === i ? { ...l, ...patch } : l)) });
  const currencies = CURRENCIES.includes(form.currency) ? CURRENCIES : [form.currency, ...CURRENCIES];

  return (
    <FormDrawer open onClose={onClose} title={vendor ? `Edit ${vendor.company}` : "Add a vendor"} dirty={!same(form, start)} onSave={submit} saving={save.isPending} action={vendor ? "Save changes" : "Add vendor"}>
      <div className="space-y-4">
        <Field label="Company" error={tried ? errors.company : undefined}><Input autoFocus value={form.company} onChange={(e) => set({ company: e.target.value })} /></Field>
        <Field label="Write to them by" hint={chat ? "Rate requests and reminders go to their phone. Queries about bills go by email, when there is one." : undefined}><Select value={form.write_to} onChange={(e) => set({ write_to: e.target.value as Values["write_to"] })}><option value="email">Email</option><option value="whatsapp">WhatsApp</option></Select></Field>
        <Field label="Email" optional={chat} error={tried ? errors.email : undefined} hint={chat ? undefined : "Rate requests go here"}><Input type="email" value={form.email ?? ""} onChange={(e) => { save.reset(); set({ email: e.target.value }); }} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Contact" optional><Input value={form.contact_name ?? ""} onChange={(e) => set({ contact_name: e.target.value })} /></Field>
          <Field label="Phone" optional={!chat} error={tried ? errors.phone : undefined}><Input type="tel" value={form.phone ?? ""} onChange={(e) => set({ phone: e.target.value })} /></Field>
        </div>
      </div>

      <FormSection title="What they do" hint="Used to suggest who to ask for a rate.">
        <Field label="Kind"><Select value={form.kind} onChange={(e) => set({ kind: e.target.value as Values["kind"] })}>{Object.entries(PARTNER_KIND).map(([k, label]) => <option key={k} value={k}>{label}</option>)}</Select></Field>
        <div role="group" aria-label="Modes">
          <p className="mb-2 text-sm font-medium">Modes</p>
          <div className="flex flex-wrap gap-x-6 gap-y-3">
            {(Object.keys(MODE) as Mode[]).map((m) => <Checkbox key={m} label={MODE[m]} checked={form.modes.includes(m)} onCheckedChange={(on) => set({ modes: on ? [...form.modes, m] : form.modes.filter((x) => x !== m) })} />)}
          </div>
        </div>
        <div role="group" aria-label="Lanes">
          <p className="mb-2 text-sm font-medium">Lanes <span className="font-normal text-muted">leave one side empty for "anywhere"</span></p>
          <ul className="space-y-2">
            {form.lanes.map((lane, i) => (
              <li key={i} className="flex items-center gap-2">
                <Input aria-label={`Lane ${i + 1}, from`} placeholder="From" value={lane.origin ?? ""} onChange={(e) => setLane(i, { origin: e.target.value })} />
                <span className="text-sm text-muted">to</span>
                <Input aria-label={`Lane ${i + 1}, to`} placeholder="To" value={lane.destination ?? ""} onChange={(e) => setLane(i, { destination: e.target.value })} />
                <IconButton label={`Remove lane ${i + 1}`} onClick={() => set({ lanes: form.lanes.filter((_, j) => j !== i) })}><X /></IconButton>
              </li>
            ))}
          </ul>
          <Button size="sm" className={form.lanes.length ? "mt-2" : ""} icon={<Plus className="size-4" />} onClick={() => set({ lanes: [...form.lanes, { origin: "", destination: "" }] })}>Add a lane</Button>
        </div>
        <Checkbox label="Preferred: suggest them first" checked={form.preferred} onCheckedChange={(on) => set({ preferred: on === true })} />
      </FormSection>

      <FormSection title="Money">
        <div className="grid grid-cols-2 gap-3">
          <Field label="Bills in"><Select value={form.currency} onChange={(e) => set({ currency: e.target.value })}>{currencies.map((c) => <option key={c}>{c}</option>)}</Select></Field>
          <Field label="Payment terms, days" optional><Input inputMode="numeric" placeholder="30" value={form.payment_terms_days ?? ""} onChange={(e) => { const n = e.target.value.replace(/\D/g, ""); set({ payment_terms_days: n ? Math.min(365, Number(n)) : null }); }} /></Field>
        </div>
      </FormSection>

      <FormSection title="Licence and insurance" hint="We warn you 30 days before either runs out.">
        <Field label="Number in your ERP" optional hint="Such as the SAP supplier number. Approved bills are booked on it."><Input value={form.erp_code ?? ""} maxLength={40} className="font-ref" onChange={(e) => set({ erp_code: e.target.value })} /></Field>
        <Field label="Licence number" optional><Input value={form.license_number ?? ""} onChange={(e) => set({ license_number: e.target.value })} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Licence expires" optional><Input type="date" value={form.license_expires_on ?? ""} onChange={(e) => set({ license_expires_on: e.target.value || null })} /></Field>
          <Field label="Insurance expires" optional><Input type="date" value={form.insurance_expires_on ?? ""} onChange={(e) => set({ insurance_expires_on: e.target.value || null })} /></Field>
        </div>
      </FormSection>

      <FormSection title="Anything else">
        <Field label="Address" optional><Textarea rows={2} value={form.address ?? ""} onChange={(e) => set({ address: e.target.value })} /></Field>
        <Field label="Your own rating" optional>
          <Select value={form.rating ?? ""} onChange={(e) => set({ rating: e.target.value ? Number(e.target.value) : null })}>
            <option value="">Not rated</option>
            {["1, avoid", "2, poor", "3, fine", "4, good", "5, excellent"].map((label, i) => <option key={label} value={i + 1}>{label}</option>)}
          </Select>
        </Field>
        <Field label="Notes" optional hint="Only your team sees this"><Textarea rows={3} value={form.notes ?? ""} onChange={(e) => set({ notes: e.target.value })} /></Field>
      </FormSection>
    </FormDrawer>
  );
}
