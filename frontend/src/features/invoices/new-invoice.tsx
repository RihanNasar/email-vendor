import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { FileText, Upload, X } from "lucide-react";
import { call, client, form, type S } from "@/api/client";
import { keys, useAction, useCompany, usePartners } from "@/api/hooks";
import { useShipment, useShipments } from "@/features/shipments/data";
import { fmtSize } from "@/lib/format";
import { CURRENCIES } from "@/lib/labels";
import { Button, buttonClass, Dialog, Field, IconButton, Input, LinesEditor, Select, Skeleton, type Line } from "@/ui";

export function NewInvoice({ onClose, shipmentId, vendorId }: { onClose: () => void; shipmentId?: number; vendorId?: number }) {
  // The defaults come from the shipment, so wait for it rather than overwrite what someone has started typing.
  if (shipmentId) return <WithShipment id={shipmentId} vendorId={vendorId} onClose={onClose} />;
  return <InvoiceForm onClose={onClose} vendorId={vendorId} />;
}

function WithShipment({ id, vendorId, onClose }: { id: number; vendorId?: number; onClose: () => void }) {
  const shipment = useShipment(id);
  if (shipment.isPending) return <Dialog open onOpenChange={onClose} title="Add an invoice"><Skeleton className="h-60" /></Dialog>;
  return <InvoiceForm onClose={onClose} vendorId={vendorId ?? shipment.data?.partner?.id} shipment={shipment.data} />;
}

function InvoiceForm({ onClose, vendorId, shipment }: { onClose: () => void; vendorId?: number; shipment?: S["ShipmentOut"] }) {
  const navigate = useNavigate();
  const base = useCompany()?.base_currency ?? "USD";
  const vendors = usePartners({ limit: 500 }).data?.items ?? [];
  const [vendor, setVendor] = useState(vendorId ? String(vendorId) : "");
  const [job, setJob] = useState(shipment ? String(shipment.id) : "");
  const [picked, setPicked] = useState(shipment?.currency ?? "");
  const [number, setNumber] = useState("");
  const [issued, setIssued] = useState("");
  const [due, setDue] = useState("");
  const [lines, setLines] = useState<Line[]>([{ label: "", amount: 0 }]);
  const [file, setFile] = useState<File | null>(null);
  const [tried, setTried] = useState(false);
  const jobs = useShipments({ view: "all", partner_id: Number(vendor) || undefined, limit: 200 }).data?.items ?? [];
  const chosen = useShipment(Number(job), Boolean(job)).data;
  const currency = picked || chosen?.currency || base;
  const terms = chosen?.cost_lines.map((l) => l.label) ?? [];
  const filled = lines.filter((l) => l.label.trim() || l.amount);
  const problems = {
    vendor: vendor ? undefined : "Who sent it?",
    number: number.trim() ? undefined : "It is printed on the invoice",
    lines: !filled.length ? "Add at least one charge" : filled.some((l) => !l.label.trim()) ? "Every charge needs a name" : undefined,
  };
  const ok = !Object.values(problems).some(Boolean);

  const create = useAction<void, S["InvoiceOut"]>({
    run: async () => {
      const stored = file ? await call(client.POST("/api/v1/files", form({ file }))) : null;
      return call(client.POST("/api/v1/invoices", {
        body: {
          number: number.trim(), partner_id: Number(vendor), shipment_id: Number(job) || null, currency,
          lines: filled.map((l) => ({ label: l.label.trim(), amount: l.amount })), issued_on: issued || null, due_on: due || null, file_id: stored?.id ?? null,
        },
      }));
    },
    refresh: [keys.invoices, keys.shipments],
    success: (i) => (i.findings.length ? `${i.number} added. It does not match what was agreed` : i.expected_total != null ? `${i.number} added. It matches what was agreed` : `${i.number} added`),
    onDone: (i) => navigate(`/invoices/${i.id}`),
  });

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }} size="lg" title="Add an invoice" description="It is checked against the agreed rate as soon as you save it."
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" loading={create.isPending} onClick={() => { setTried(true); if (ok) create.mutate(); }}>Add and check</Button></>}>
      <div className="grid gap-x-4 gap-y-5 md:grid-cols-2">
        <Field label="Vendor" error={tried ? problems.vendor : undefined}>
          <Select value={vendor} onChange={(e) => { setVendor(e.target.value); if (!shipment) setJob(""); }}><option value="">Choose a vendor</option>{vendors.map((v) => <option key={v.id} value={v.id}>{v.company}</option>)}</Select>
        </Field>
        <Field label="Invoice number" error={tried ? problems.number : undefined}><Input value={number} onChange={(e) => setNumber(e.target.value)} className="font-ref" autoComplete="off" spellCheck={false} /></Field>
        <Field label="Shipment" optional hint={job ? undefined : "Without one there is no agreed rate to check against."}>
          <Select value={job} onChange={(e) => setJob(e.target.value)}>
            <option value="">Not linked</option>
            {shipment && !jobs.some((s) => s.id === shipment.id) && <option value={shipment.id}>{shipment.ref}</option>}
            {jobs.map((s) => <option key={s.id} value={s.id}>{s.ref}: {s.origin ?? "?"} to {s.destination ?? "?"}</option>)}
          </Select>
        </Field>
        <Field label="Currency"><Select value={currency} onChange={(e) => setPicked(e.target.value)}>{[...new Set([currency, ...CURRENCIES])].map((c) => <option key={c}>{c}</option>)}</Select></Field>
        <Field label="Issued on" optional><Input type="date" value={issued} onChange={(e) => setIssued(e.target.value)} /></Field>
        <Field label="Due on" optional hint="Empty: worked out from the vendor's payment terms."><Input type="date" value={due} onChange={(e) => setDue(e.target.value)} /></Field>
        <fieldset className="md:col-span-2">
          <legend className="mb-1.5 text-sm font-medium">Charges, as written on the invoice</legend>
          <LinesEditor lines={lines} onChange={setLines} currency={currency} suggestions={terms} />
          {tried && problems.lines && <p className="mt-1 text-sm text-over" role="alert">{problems.lines}</p>}
        </fieldset>
        <div className="md:col-span-2">
          <p className="mb-1.5 text-sm font-medium">The document <span className="font-normal text-muted">optional</span></p>
          {file ? (
            <p className="flex h-11 items-center gap-2 rounded border border-line px-3"><FileText className="size-4 text-muted" aria-hidden /><span className="min-w-0 flex-1 truncate">{file.name}</span><span className="num text-xs text-muted">{fmtSize(file.size)}</span><IconButton size="sm" label="Remove the file" onClick={() => setFile(null)}><X /></IconButton></p>
          ) : (
            <label className={buttonClass("secondary", "md", "cursor-pointer has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-action")}>
              <Upload className="size-4" aria-hidden />Choose a PDF or photo
              <input type="file" accept="application/pdf,image/*" className="sr-only" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
            </label>
          )}
        </div>
      </div>
    </Dialog>
  );
}
