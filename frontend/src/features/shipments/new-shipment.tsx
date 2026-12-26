import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { call, client, type S } from "@/api/client";
import { keys, useAction, useCustomers, usePartners } from "@/api/hooks";
import { MODE } from "@/lib/labels";
import { Button, Dialog, Field, Input, Segmented, Select } from "@/ui";
import { ContainerHint } from "./container-field";

type Mode = NonNullable<S["ShipmentIn"]["mode"]>;

export function NewShipment({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const navigate = useNavigate();
  const create = useAction<S["ShipmentIn"], S["ShipmentOut"]>({
    run: (body) => call(client.POST("/api/v1/shipments", { body })),
    refresh: [keys.shipments],
    success: (s) => `${s.ref} created`,
    onDone: (s) => navigate(`/shipments/${s.id}`),
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange} size="lg" title="New shipment"
      description="For jobs that did not start as a quote. The steps and the document checklist are added for you."
      footer={<><Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant="primary" type="submit" form="new-shipment" loading={create.isPending}>Create shipment</Button></>}>
      <Form onCreate={(body) => { if (!create.isPending) create.mutate(body); }} />
    </Dialog>
  );
}

function Form({ onCreate }: { onCreate: (body: S["ShipmentIn"]) => void }) {
  const customers = useCustomers({ limit: 500 }).data?.items ?? [];
  const vendors = usePartners({ active: true, limit: 500 }).data?.items ?? [];
  const [mode, setMode] = useState<Mode>("sea");
  const [container, setContainer] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});

  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const text = (name: string) => String(data.get(name) ?? "").trim() || null;
    const number = (name: string) => { const value = Number((text(name) ?? "").replace(/,/g, "")); return value > 0 ? value : null; };
    const found: Record<string, string> = {};
    if (!text("origin")) found.origin = "Where does it start?";
    if (!text("destination")) found.destination = "Where is it going?";
    if (text("etd") && text("eta") && text("eta")! < text("etd")!) found.eta = "This is before the departure";
    setErrors(found);
    const first = Object.keys(found)[0];
    if (first) { (e.currentTarget.elements.namedItem(first) as HTMLElement | null)?.focus(); return; }
    onCreate({
      mode, origin: text("origin"), destination: text("destination"), origin_country: text("origin_country"), destination_country: text("destination_country"),
      customer_id: Number(text("customer_id")) || null, partner_id: Number(text("partner_id")) || null,
      commodity: text("commodity"), weight_kg: number("weight_kg"), container_no: text("container_no"), bl_no: text("bl_no"),
      etd: text("etd"), eta: text("eta"), hazardous: false,
    });
  };

  return (
    <form id="new-shipment" onSubmit={submit} noValidate
      onChange={(e) => { const { name } = e.target as unknown as HTMLInputElement; if (errors[name]) setErrors((now) => ({ ...now, [name]: "" })); }} className="grid gap-x-4 gap-y-5 md:grid-cols-2">
      <div className="space-y-1.5 md:col-span-2">
        <span className="block text-sm font-medium">Mode</span>
        <Segmented label="Mode" value={mode} onChange={setMode} options={(Object.keys(MODE) as Mode[]).map((value) => ({ value, label: MODE[value] }))} />
      </div>
      <Field label="From" error={errors.origin}><Input name="origin" placeholder={mode === "air" ? "Airport or city" : "Port or city"} /></Field>
      <Field label="To" error={errors.destination}><Input name="destination" placeholder={mode === "air" ? "Airport or city" : "Port or city"} /></Field>
      <Field label="Origin country" optional><Input name="origin_country" placeholder="China" /></Field>
      <Field label="Destination country" optional hint="Within one country there is no customs step."><Input name="destination_country" placeholder="Saudi Arabia" /></Field>
      <Field label="Customer" optional>
        <Select name="customer_id" defaultValue=""><option value="">Choose later</option>{customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select>
      </Field>
      <Field label="Vendor" optional>
        <Select name="partner_id" defaultValue=""><option value="">Choose later</option>{vendors.map((p) => <option key={p.id} value={p.id}>{p.company}</option>)}</Select>
      </Field>
      <Field label="Goods" optional><Input name="commodity" placeholder="Ceramic tiles" /></Field>
      <Field label="Weight in kg" optional><Input name="weight_kg" inputMode="decimal" className="num" /></Field>
      {mode !== "air" && mode !== "road" && (
        <Field label="Container" optional hint={<ContainerHint value={container} />}>
          <Input name="container_no" value={container} onChange={(e) => setContainer(e.target.value.toUpperCase())} className="font-ref" autoComplete="off" spellCheck={false} />
        </Field>
      )}
      <Field label={mode === "air" ? "Air waybill number" : "B/L number"} optional><Input name="bl_no" className="font-ref" autoComplete="off" spellCheck={false} /></Field>
      <Field label="Departure" optional><Input type="date" name="etd" /></Field>
      <Field label="Arrival" optional error={errors.eta}><Input type="date" name="eta" /></Field>
    </form>
  );
}
