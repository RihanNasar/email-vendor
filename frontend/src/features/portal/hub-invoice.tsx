import { useState } from "react";
import { FileText, X } from "lucide-react";
import { toast } from "sonner";
import { call, client, form, type S } from "@/api/client";
import { useAction } from "@/api/hooks";
import { fmtMoney } from "@/lib/format";
import { CURRENCIES } from "@/lib/labels";
import { Button, Dialog, Field, IconButton, Input, LinesEditor, Select, type Line } from "@/ui";
import { UploadButton } from "./upload-button";

export function HubInvoiceDialog({ token, hub, jobId, onHub, onClose }: { token: string; hub: S["PublicHub"]; jobId?: number; onHub: (hub: S["PublicHub"]) => void; onClose: () => void }) {
  const [job, setJob] = useState(jobId ? String(jobId) : "");
  const [number, setNumber] = useState("");
  const [picked, setPicked] = useState("");
  const [due, setDue] = useState("");
  const [lines, setLines] = useState<Line[]>([{ label: "", amount: 0 }]);
  const [file, setFile] = useState<File | null>(null);
  const [tried, setTried] = useState(false);
  const chosen = hub.jobs.find((j) => String(j.shipment_id) === job);
  const currency = picked || chosen?.currency || hub.currency;
  const filled = lines.filter((l) => l.label.trim() || l.amount);
  const problems = {
    number: number.trim() ? undefined : "As printed on your invoice",
    lines: !filled.length ? "Add at least one charge" : filled.some((l) => !l.label.trim()) ? "Every charge needs a name" : undefined,
  };
  const path = { token };
  const send = useAction<void, S["PublicHub"]>({
    run: async () => {
      const next = await call(client.POST("/api/v1/public/hub/{token}/invoices", {
        params: { path }, body: { number: number.trim(), shipment_id: Number(job) || null, currency, due_on: due || null, lines: filled.map((l) => ({ label: l.label.trim(), amount: l.amount })) },
      }));
      if (file && job)
        await call(client.POST("/api/v1/public/hub/{token}/files", { params: { path }, ...form({ file, shipment_id: Number(job), doc_type: "vendor_invoice" }) }))
          .catch((e: Error) => toast.error(`The invoice is in, but the file did not upload. ${e.message}`));
      return next;
    },
    success: `Invoice ${number.trim()} sent. You can follow it here`,
    onDone: (next) => { onHub(next); onClose(); },
  });

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }} title="Send an invoice" description={`To ${hub.company.name}. You will see here when it is approved and paid.`}
      footer={<Button size="lg" variant="primary" className="max-sm:w-full" loading={send.isPending} onClick={() => { setTried(true); if (!problems.number && !problems.lines) send.mutate(); }}>Send invoice</Button>}>
      <div className="grid gap-x-4 gap-y-5 sm:grid-cols-2">
        <Field label="For which job" hint={job ? undefined : "Choosing the job gets it approved faster."}>
          <Select value={job} onChange={(e) => setJob(e.target.value)}><option value="">Not one of these</option>{hub.jobs.map((j) => <option key={j.shipment_id} value={j.shipment_id}>{j.ref}: {j.origin ?? "?"} to {j.destination ?? "?"}</option>)}</Select>
        </Field>
        <Field label="Invoice number" error={tried ? problems.number : undefined}><Input value={number} maxLength={100} onChange={(e) => setNumber(e.target.value)} autoComplete="off" spellCheck={false} /></Field>
        <Field label="Currency"><Select value={currency} onChange={(e) => setPicked(e.target.value)}>{[...new Set([currency, ...CURRENCIES])].map((c) => <option key={c}>{c}</option>)}</Select></Field>
        <Field label="Due on" optional><Input type="date" value={due} onChange={(e) => setDue(e.target.value)} /></Field>
        <fieldset className="sm:col-span-2">
          <legend className="mb-1.5 text-sm font-medium">Charges</legend>
          <LinesEditor lines={lines} onChange={setLines} currency={currency} suggestions={["Freight", "Handling", "Customs clearance", "Delivery"]} />
          {tried && problems.lines && <p role="alert" className="mt-1 text-sm text-over">{problems.lines}</p>}
          {chosen?.agreed_total != null && <p className="num mt-2 text-sm text-muted">Agreed for this job: {fmtMoney(chosen.agreed_total, chosen.currency)}. A bill that matches is approved quickest.</p>}
        </fieldset>
        {job && (
          <div className="sm:col-span-2">
            {file
              ? <p className="flex h-11 items-center gap-2 rounded border border-line px-3"><FileText className="size-4 shrink-0 text-muted" aria-hidden /><span className="min-w-0 flex-1 truncate">{file.name}</span><IconButton label="Remove the file" size="sm" onClick={() => setFile(null)}><X /></IconButton></p>
              : <UploadButton onFile={setFile} icon={<FileText className="size-4" aria-hidden />}>Add the PDF or a photo</UploadButton>}
          </div>
        )}
        <p className="text-sm text-muted sm:col-span-2">Do not write bank details here. For your safety, {hub.company.name} only confirms them by phone.</p>
      </div>
    </Dialog>
  );
}
