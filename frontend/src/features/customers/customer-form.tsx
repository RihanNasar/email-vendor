import { useState } from "react";
import { ApiError, call, client, type S } from "@/api/client";
import { keys, useAction, useCompany } from "@/api/hooks";
import { FormDrawer } from "@/features/vendors/form-drawer";
import { Field, Input, Textarea } from "@/ui";

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** Adds a customer, or edits `customer`. Mounted only while open. */
export function CustomerForm({ customer, onClose, onSaved }: { customer?: S["CustomerOut"]; onClose: () => void; onSaved?: (customer: S["CustomerOut"]) => void }) {
  const standard = useCompany()?.default_markup_pct;
  const [start] = useState({
    name: customer?.name ?? "", contact_name: customer?.contact_name ?? "", email: customer?.email ?? "", domain: customer?.domain ?? "",
    phone: customer?.phone ?? "", default_markup_pct: customer?.default_markup_pct?.toString() ?? "", notes: customer?.notes ?? "",
    payment_terms_days: customer?.payment_terms_days?.toString() ?? "", billing_address: customer?.billing_address ?? "", tax_number: customer?.tax_number ?? "",
  });
  const [form, setForm] = useState(start);
  const [tried, setTried] = useState(false);
  const set = (patch: Partial<typeof form>) => { save.reset(); setForm((f) => ({ ...f, ...patch })); };
  const markup = form.default_markup_pct.trim() ? Number(form.default_markup_pct.replace(",", ".")) : null;

  const terms = form.payment_terms_days.trim() ? Number(form.payment_terms_days) : null;

  const save = useAction({
    run: () => {
      const values: S["CustomerIn"] = {
        name: form.name.trim(), contact_name: form.contact_name.trim() || null, email: form.email.trim() || null, domain: form.domain.trim() || null,
        phone: form.phone.trim() || null, default_markup_pct: markup, notes: form.notes.trim() || null,
        payment_terms_days: terms, billing_address: form.billing_address.trim() || null, tax_number: form.tax_number.trim() || null,
      };
      if (!customer) return call(client.POST("/api/v1/customers", { body: values }));
      const changed = Object.fromEntries(Object.entries(values).filter(([key]) => form[key as keyof typeof form] !== start[key as keyof typeof start]));
      return call(client.PATCH("/api/v1/customers/{customer_id}", { params: { path: { customer_id: customer.id } }, body: changed }));
    },
    refresh: [keys.customers],
    success: (c) => (customer ? "Saved" : `Added ${c.name}`),
    onDone: (c) => { onSaved?.(c); onClose(); },
  });
  const refused = save.error instanceof ApiError ? save.error : null;
  const errors = {
    name: form.name.trim() ? undefined : "Enter the customer's name",
    email: form.email.trim() && !EMAIL.test(form.email.trim()) ? "Enter a full email address" : refused?.status === 409 ? refused.message : undefined,
    domain: refused?.status === 400 && /domain|identify/.test(refused.message) ? refused.message : undefined,
    terms: terms != null && !(Number.isInteger(terms) && terms >= 0 && terms <= 365) ? "Enter days, from 0 to 365" : undefined,
    markup: markup != null && !(markup >= 0 && markup <= 500) ? "Enter a percentage from 0 to 500" : undefined,
  };
  const submit = () => {
    setTried(true);
    if (form.name.trim() && (!form.email.trim() || EMAIL.test(form.email.trim())) && !errors.markup && !errors.terms) save.mutate();
  };
  const show = (key: keyof typeof errors) => (tried ? errors[key] : undefined);

  return (
    <FormDrawer open onClose={onClose} title={customer ? `Edit ${customer.name}` : "Add a customer"} dirty={JSON.stringify(form) !== JSON.stringify(start)} onSave={submit} saving={save.isPending} action={customer ? "Save changes" : "Add customer"}>
      <div className="space-y-4">
        <Field label="Company or person" error={show("name")}><Input autoFocus value={form.name} onChange={(e) => set({ name: e.target.value })} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Contact" optional><Input value={form.contact_name} onChange={(e) => set({ contact_name: e.target.value })} /></Field>
          <Field label="Phone" optional><Input type="tel" value={form.phone} onChange={(e) => set({ phone: e.target.value })} /></Field>
        </div>
        <Field label="Email" optional error={show("email")}><Input type="email" value={form.email} onChange={(e) => set({ email: e.target.value })} /></Field>
        <Field label="Company domain" optional error={show("domain")} hint="Mail from anyone at this domain is filed under this customer"><Input placeholder="company.com" autoCapitalize="none" value={form.domain} onChange={(e) => set({ domain: e.target.value })} /></Field>
        <Field label="Usual markup, %" optional error={show("markup")} hint={standard != null ? `Leave empty to use your standard ${standard}%` : "Leave empty to use your standard markup"}><Input inputMode="decimal" className="w-28" value={form.default_markup_pct} onChange={(e) => set({ default_markup_pct: e.target.value })} /></Field>
        <Field label="Address for invoices" optional><Textarea rows={3} maxLength={1000} value={form.billing_address} onChange={(e) => set({ billing_address: e.target.value })} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Tax number" optional><Input value={form.tax_number} maxLength={50} onChange={(e) => set({ tax_number: e.target.value })} /></Field>
          <Field label="Days to pay" optional error={show("terms")}><Input inputMode="numeric" className="w-28" value={form.payment_terms_days} onChange={(e) => set({ payment_terms_days: e.target.value })} /></Field>
        </div>
        <Field label="Notes" optional hint="Only your team sees this"><Textarea rows={4} value={form.notes} onChange={(e) => set({ notes: e.target.value })} /></Field>
      </div>
    </FormDrawer>
  );
}
