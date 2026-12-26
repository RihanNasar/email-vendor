import { useState } from "react";
import { Camera, Check, FileUp, TriangleAlert } from "lucide-react";
import { call, client, form, type S } from "@/api/client";
import { useAction } from "@/api/hooks";
import { momentOn, todayIso } from "@/features/shipments/dates";
import { daysUntil, fmtDate, fmtMoney } from "@/lib/format";
import { SHIPMENT_STATUS } from "@/lib/labels";
import { Button, Dialog, Field, Input, MilestoneRail, Select, Tag, Textarea } from "@/ui";
import { HubProblemDialog } from "./hub-problem";
import { UploadButton } from "./upload-button";

type Job = S["PublicHubJob"];
type Step = Job["milestones"][number];
type DocType = S["DocumentSlotOut"]["doc_type"];

interface Props { token: string; job: Job; onHub: (hub: S["PublicHub"]) => void; onInvoice: () => void; lead: boolean; broker: boolean }

export function JobCard({ token, job, onHub, onInvoice, lead, broker }: Props) {
  const [step, setStep] = useState<Step | null>(null);
  const [sending, setSending] = useState(false);
  const [proof, setProof] = useState(false);
  const [trouble, setTrouble] = useState(false);
  const running = job.status !== "delivered" && job.status !== "cancelled";
  const last = job.milestones.reduce((max, m, i) => (m.done_at ? i : max), -1);
  const next = job.milestones[last + 1];
  // Only a customs broker may confirm clearance. For others the step after it is the next one they can report.
  const report = next?.code === "customs_cleared" && !broker ? job.milestones[last + 2] : next;
  const delivering = job.milestones.some((m) => m.done_at && (m.code === "out_for_delivery" || m.code === "delivered"));
  const upload = useAction<{ file: File; doc_type: DocType }, S["PublicHub"]>({
    run: (u) => call(client.POST("/api/v1/public/hub/{token}/files", { params: { path: { token } }, ...form({ file: u.file, doc_type: u.doc_type, shipment_id: job.shipment_id }) })),
    success: "Received, thank you",
    onDone: (hub, { doc_type }) => { onHub(hub); setSending(false); if (doc_type === "proof_of_delivery") setProof(true); },
  });

  return (
    <article className="sheet" aria-label={`Job ${job.ref}`}>
      <div className="space-y-3 py-4">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="font-ref text-sm text-muted">{job.ref}</p>
            <h3 className="text-xl leading-tight">{job.origin ?? "?"} to {job.destination ?? "?"}</h3>
            <p className="text-sm text-muted">{[job.commodity, job.agreed_total != null && `agreed ${fmtMoney(job.agreed_total, job.currency)}`].filter(Boolean).join(", ")}</p>
          </div>
          <Tag tone={SHIPMENT_STATUS[job.status].tone} className="mt-0.5">{SHIPMENT_STATUS[job.status].label}</Tag>
        </div>
        <MilestoneRail milestones={job.milestones} />
        {job.problem && <p className="break-words rounded-sm bg-over-soft px-3 py-2 text-sm text-over">You reported: {job.problem}</p>}
        {next && (
          <p className="text-sm">
            <span className="text-muted">Next: </span><span className="font-medium">{next.label}</span>
            {next.planned_on && <span className={daysUntil(next.planned_on) < 0 ? "text-over" : "text-muted"}>, planned {fmtDate(next.planned_on)}</span>}
          </p>
        )}
      </div>
      <div className="flex flex-wrap gap-2 border-t border-line py-3">
        {report && <Button size="lg" variant={lead ? "primary" : "secondary"} className="max-sm:basis-full" icon={<Check className="size-4" />} onClick={() => setStep(report)}>Mark {report.label.toLowerCase()}</Button>}
        {delivering
          ? <UploadButton icon={<Camera className="size-4" aria-hidden />} busy={upload.isPending} onFile={(file) => upload.mutate({ file, doc_type: "proof_of_delivery" })}>{proof ? "Send another proof" : "Proof of delivery"}</UploadButton>
          : <Button size="lg" variant="ghost" className="max-sm:flex-1 max-sm:px-2" icon={<FileUp className="size-4" />} onClick={() => setSending(true)}>Send a document</Button>}
        <Button size="lg" variant="ghost" className="max-sm:flex-1 max-sm:px-2" onClick={onInvoice}>Invoice this job</Button>
        {running && !job.problem && <Button size="lg" variant="ghost" className="max-sm:basis-full" icon={<TriangleAlert className="size-4" />} onClick={() => setTrouble(true)}>Something went wrong</Button>}
      </div>
      {trouble && <HubProblemDialog token={token} job={job} next={next?.label} onHub={onHub} onClose={() => setTrouble(false)} />}
      {step && <StepDialog token={token} job={job} step={step} onHub={onHub} onClose={() => setStep(null)} />}
      <Dialog open={sending} onOpenChange={setSending} size="sm" title={`Send a document for ${job.ref}`}>
        <DocumentForm busy={upload.isPending} onSend={(file, doc_type) => upload.mutate({ file, doc_type })} />
      </Dialog>
    </article>
  );
}

const SENDABLE: [DocType, string][] = [
  ["bill_of_lading", "Bill of lading"], ["air_waybill", "Air waybill"], ["customs_declaration", "Customs declaration"],
  ["proof_of_delivery", "Proof of delivery"], ["packing_list", "Packing list"], ["other", "Something else"],
];

function DocumentForm({ busy, onSend }: { busy: boolean; onSend: (file: File, doc_type: DocType) => void }) {
  const [type, setType] = useState<DocType>("bill_of_lading");
  return (
    <div className="space-y-5 pb-2">
      <Field label="What is it?"><Select value={type} onChange={(e) => setType(e.target.value as DocType)}>{SENDABLE.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</Select></Field>
      <UploadButton variant="primary" busy={busy} icon={<Camera className="size-4" aria-hidden />} onFile={(file) => onSend(file, type)}>Take a photo or choose a file</UploadButton>
    </div>
  );
}

function StepDialog({ token, job, step, onHub, onClose }: { token: string; job: Job; step: Step; onHub: Props["onHub"]; onClose: () => void }) {
  const today = todayIso();
  const [day, setDay] = useState(today);
  const [note, setNote] = useState("");
  const save = useAction<void, S["PublicHub"]>({
    run: () => call(client.POST("/api/v1/public/hub/{token}/milestone", { params: { path: { token } }, body: { shipment_id: job.shipment_id, code: step.code, done_at: day === today ? null : momentOn(day), note: note.trim() || null } })),
    success: `${job.ref}: ${step.label.toLowerCase()}. Thank you`,
    onDone: (hub) => { onHub(hub); onClose(); },
  });
  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }} size="sm" title={`${job.ref}: ${step.label.toLowerCase()}?`} description={`${job.origin ?? "?"} to ${job.destination ?? "?"}`}
      footer={<Button size="lg" variant="primary" className="max-sm:w-full" disabled={!day} loading={save.isPending} onClick={() => save.mutate()}>Yes, {step.label.toLowerCase()}{day === today ? " now" : ` on ${fmtDate(day)}`}</Button>}>
      <div className="space-y-4">
        <Field label="When"><Input type="date" className="h-11" max={today} value={day} onChange={(e) => setDay(e.target.value)} /></Field>
        <Field label="Anything we should know?" optional><Textarea rows={2} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Driver's name, truck number, a delay" /></Field>
      </div>
    </Dialog>
  );
}
