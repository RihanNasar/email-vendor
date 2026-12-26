import { useState } from "react";
import { FileCode2, X } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { call, client, form, type S } from "@/api/client";
import { keys, useAction, usePartners } from "@/api/hooks";
import { fmtSize, plural } from "@/lib/format";
import { Button, buttonClass, Dialog, Field, IconButton, Select } from "@/ui";

/** One file can hold many bills. */
export function EdiUpload({ onClose, vendorId }: { onClose: () => void; vendorId?: number }) {
  const navigate = useNavigate();
  const vendors = usePartners({ limit: 500 }).data?.items ?? [];
  const [vendor, setVendor] = useState(vendorId ? String(vendorId) : "");
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<S["EdiResult"] | null>(null);
  const send = useAction({
    run: () => call(client.POST("/api/v1/invoices/edi", form({ partner_id: Number(vendor), file }))),
    refresh: [keys.invoices, keys.shipments, keys.desk],
    success: (r) => `${plural(r.invoices.length, "invoice")} added and checked`,
    onDone: (r) => { if (r.left_out.length) setResult(r); else { onClose(); if (r.invoices.length === 1) navigate(`/invoices/${r.invoices[0].id}`); } },
  });
  if (result) return (
    <Dialog open onOpenChange={onClose} size="sm" title={`${plural(result.invoices.length, "invoice")} added`} footer={<Button variant="primary" onClick={onClose}>Done</Button>}>
      <p className="mb-2">Not everything in the file could be added:</p>
      <ul className="list-disc space-y-1 pl-5">{result.left_out.map((x) => <li key={x} className="break-words">{x}</li>)}</ul>
    </Dialog>
  );
  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }} size="sm" title="Add an EDI file" description="X12 210 or 310, or EDIFACT INVOIC. Every bill in it is matched to its shipment and checked."
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" disabled={!vendor || !file} loading={send.isPending} onClick={() => send.mutate()}>Add and check</Button></>}>
      <div className="space-y-4">
        <Field label="Vendor"><Select value={vendor} onChange={(e) => setVendor(e.target.value)}><option value="">Choose a vendor</option>{vendors.map((v) => <option key={v.id} value={v.id}>{v.company}</option>)}</Select></Field>
        {file ? (
          <p className="flex h-11 items-center gap-2 rounded border border-line px-3"><FileCode2 className="size-4 text-muted" aria-hidden /><span className="min-w-0 flex-1 truncate">{file.name}</span><span className="num text-xs text-muted">{fmtSize(file.size)}</span><IconButton size="sm" label="Remove the file" onClick={() => setFile(null)}><X /></IconButton></p>
        ) : (
          <label className={buttonClass("secondary", "md", "cursor-pointer has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-action")}>
            <FileCode2 className="size-4" aria-hidden />Choose a file
            <input type="file" className="sr-only" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </label>
        )}
        <p className="text-sm text-muted">Files that vendors email are read by themselves.</p>
      </div>
    </Dialog>
  );
}
