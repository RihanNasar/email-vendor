import { useRef, useState, type DragEvent } from "react";
import { Check, MoreHorizontal, Upload, X } from "lucide-react";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { plural } from "@/lib/format";
import { DOC_STATUS, DOC_TYPE } from "@/lib/labels";
import { Button, FileChip, IconButton, Menu, MenuItem, MenuSeparator, Panel, Tag } from "@/ui";
import type { ShipmentActions } from "./data";

type Slot = S["DocumentSlotOut"];
type DocType = Slot["doc_type"];

/** "Packing list says 12,400 kg. The shipment says 12,000 kg." */
function issueText(slot: Slot, issue: S["DocumentIssue"]): string {
  if (issue.field === "Document type") return `This looks like a ${issue.found.toLowerCase()}, not a ${issue.expected.toLowerCase()}.`;
  return `${issue.field}: the ${DOC_TYPE[slot.doc_type].toLowerCase()} says ${issue.found}. The shipment says ${issue.expected}.`;
}

export function DocumentsPanel({ shipment, actions, canEdit, onAsk, asking }: { shipment: S["ShipmentOut"]; actions: ShipmentActions; canEdit: boolean; onAsk: () => void; asking: boolean }) {
  const input = useRef<HTMLInputElement>(null);
  const [target, setTarget] = useState<DocType | undefined>();
  const [over, setOver] = useState<string | null>(null); // "any", or the row under the pointer
  const depth = useRef(0);
  const editable = canEdit && shipment.status !== "cancelled";
  const delivering = shipment.status === "delivered" || shipment.milestones.some((m) => m.done_at && (m.code === "out_for_delivery" || m.code === "delivered"));

  const send = async (files: Iterable<File>, doc_type?: DocType) => {
    // One at a time: each answer is the whole shipment, and the last one has to be the newest.
    for (const file of files) await actions.upload.mutateAsync({ file, doc_type }).catch(() => {});
  };
  const pick = (doc_type?: DocType) => { setTarget(doc_type); input.current?.click(); };
  const drop = (e: DragEvent, doc_type?: DocType) => {
    e.preventDefault(); e.stopPropagation();
    depth.current = 0; setOver(null);
    if (editable && e.dataTransfer.files.length) void send([...e.dataTransfer.files], doc_type);
  };
  const required = shipment.documents.filter((d) => d.required);
  const checked = required.filter((d) => d.status === "verified").length;

  return (
    <Panel flush className={cn("transition-colors", over && "border-action")}
      title={<>Documents {required.length > 0 && <span className="num ml-1 font-sans text-sm font-normal text-muted">{checked} of {plural(required.length, "required document")} verified</span>}</>}
      actions={editable && shipment.docs_missing > 0 && <Button size="sm" loading={asking} onClick={onAsk}>Ask for missing documents</Button>}>
      <div
        onDragEnter={(e) => { if (editable && e.dataTransfer.types.includes("Files")) { depth.current++; setOver((v) => v ?? "any"); } }}
        onDragLeave={() => { if (--depth.current <= 0) { depth.current = 0; setOver(null); } }}
        onDragOver={(e) => { if (editable) e.preventDefault(); }}
        onDrop={(e) => drop(e)}>
        <input ref={input} type="file" multiple={!target} className="sr-only" tabIndex={-1} aria-hidden
          accept="application/pdf,image/*,.xlsx,.xls,.docx,.doc,.csv"
          onChange={(e) => { const files = [...(e.target.files ?? [])]; e.target.value = ""; void send(files, target); }} />
        <ul className="divide-y divide-line">
          {shipment.documents.map((slot) => (
            <SlotRow key={slot.id} slot={slot} actions={actions} editable={editable} notYet={slot.doc_type === "proof_of_delivery" && !delivering}
              dropping={over === String(slot.id)} onOver={() => { if (editable) setOver(String(slot.id)); }} onLeave={() => setOver("any")} onDrop={(e) => drop(e, slot.doc_type)} onPick={() => pick(slot.doc_type)} />
          ))}
        </ul>
        {editable && (
          <div className={cn("m-3 flex flex-wrap items-center justify-center gap-x-3 gap-y-2 rounded border border-edge/50 px-4 py-3 text-center text-sm text-muted transition-colors", over === "any" && "border-action bg-action-soft text-ink")}>
            <span>{actions.upload.isPending ? "Reading the document" : over ? "Drop it here to have it recognised, or on a row to file it there" : "Drop files anywhere here. Each one is recognised and filed on its row."}</span>
            <Button size="sm" loading={actions.upload.isPending} icon={<Upload className="size-3.5" />} onClick={() => pick()}>Choose files</Button>
          </div>
        )}
      </div>
    </Panel>
  );
}

/** Solid once a person verified it, dashed while only software has read it. */
function StatusBox({ slot, notYet }: { slot: Slot; notYet: boolean }) {
  const style = {
    verified: "border-solid border-clear bg-clear-soft text-clear",
    received: "border-dashed border-edge",
    rejected: "border-solid border-over bg-over-soft text-over",
    missing: slot.required && !notYet ? "border-solid border-flag" : "border-solid border-edge/40",
  }[slot.status];
  return (
    <span aria-hidden className={cn("mt-1.5 grid size-5 shrink-0 place-items-center rounded-sm border-2", style)}>
      {slot.status === "verified" && <Check className="size-3.5" strokeWidth={3} />}
      {slot.status === "rejected" && <X className="size-3.5" strokeWidth={3} />}
    </span>
  );
}

interface RowProps { slot: Slot; actions: ShipmentActions; editable: boolean; notYet: boolean; dropping: boolean; onOver: () => void; onLeave: () => void; onDrop: (e: DragEvent) => void; onPick: () => void }

function SlotRow({ slot, actions, editable, notYet, dropping, onOver, onLeave, onDrop, onPick }: RowProps) {
  const name = DOC_TYPE[slot.doc_type];
  const set = (patch: S["DocumentSlotPatch"]) => actions.slot.mutate({ id: slot.id, patch });
  const busy = actions.slot.isPending && actions.slot.variables?.id === slot.id;
  const missing = slot.status === "missing";
  const status = missing ? (notYet ? { label: "After delivery", tone: "neutral" as const } : slot.required ? DOC_STATUS.missing : { label: "Optional", tone: "neutral" as const }) : DOC_STATUS[slot.status];
  return (
    <li className={cn("px-4 py-2.5 transition-colors", dropping && "bg-action-soft")} onDragEnter={onOver} onDragOver={onOver} onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) onLeave(); }} onDrop={onDrop}>
      <div className="flex items-start gap-3">
        <StatusBox slot={slot} notYet={notYet} />
        <div className="flex min-h-8 min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1.5">
          <span className="min-w-0 font-medium sm:basis-40">{name}</span>
          <Tag tone={status.tone}>{status.label}</Tag>
          {slot.file && <span className="min-w-0 max-sm:order-last max-sm:basis-full"><FileChip file={slot.file} className="h-8 max-w-full sm:max-w-64" /></span>}
          {editable && (
            <span className="ml-auto flex items-center gap-1.5">
              {slot.status === "received" && (
                <>
                  <Button size="sm" variant="ghost" disabled={busy} onClick={() => set({ status: "rejected" })}>Reject</Button>
                  <Button size="sm" loading={busy} icon={<Check className="size-3.5" />} onClick={() => set({ status: "verified" })}>{slot.issues.length ? "Accept anyway" : "Accept"}</Button>
                </>
              )}
              {(missing || slot.status === "rejected") && <Button size="sm" variant="ghost" icon={<Upload className="size-3.5" />} aria-label={`Upload ${name.toLowerCase()}`} onClick={onPick}>Upload</Button>}
              <Menu trigger={<IconButton size="sm" label={`More for ${name.toLowerCase()}`}><MoreHorizontal /></IconButton>}>
                <MenuItem onSelect={() => set({ required: !slot.required })}>{slot.required ? "Not needed for this job" : "Make it required"}</MenuItem>
                {slot.file && <MenuItem onSelect={onPick}>Replace the file</MenuItem>}
                {(slot.status === "verified" || slot.status === "rejected") && <MenuItem onSelect={() => set({ status: "received" })}>Check it again</MenuItem>}
                {slot.file && <><MenuSeparator /><MenuItem danger onSelect={() => set({ file_id: null })}>Take the file off this row</MenuItem></>}
              </Menu>
            </span>
          )}
        </div>
      </div>
      {slot.issues.length > 0 && (
        <ul className={cn("ml-8 mt-2 space-y-1 rounded-sm px-3 py-2 text-sm", slot.status === "verified" ? "bg-sunken text-muted" : "bg-flag-soft text-flag-text")}>
          {slot.issues.map((issue, i) => <li key={i}>{issueText(slot, issue)}</li>)}
        </ul>
      )}
    </li>
  );
}
