import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AlertOctagon, Ban, ChevronLeft, ClipboardCopy, Mail, MoreHorizontal, RotateCcw, Ship } from "lucide-react";
import { toast } from "sonner";
import { ApiError, type S } from "@/api/client";
import { useCan } from "@/api/hooks";
import { daysUntil, fmtAgo, fmtDate } from "@/lib/format";
import { SHIPMENT_STATUS } from "@/lib/labels";
import { shipmentLane } from "@/map";
import { LaneHeader } from "@/map/lane-header";
import {
  Button, buttonClass, Confirm, CopyButton, Dialog, Empty, ErrorState, Field, FileChip, Fold, History, IconButton, Menu, MenuItem, MenuLabel, MenuSeparator,
  NoteBox, PageBody, Panel, Ref, Skeleton, Tag, Textarea,
} from "@/ui";
import { asTable } from "./copy";
import { cutoffNote, Cutoffs, hasCutoffs } from "./cutoffs";
import { useShipment, useShipmentActions, useShipmentEvents, type ShipmentActions } from "./data";
import { Details } from "./details";
import { DocumentsPanel } from "./documents";
import { DraftDialog } from "./draft-dialog";
import { FreeTimePanel, hasFreeTime } from "./free-time";
import { Journey } from "./journey";
import { MoneyPanel } from "./money";
import { freeTimeText } from "./row-parts";

type Shipment = S["ShipmentOut"];

export function ShipmentPage({ id: given }: { id?: number }) {
  const param = Number(useParams().id);
  const id = given ?? param;
  const query = useShipment(id);
  if (query.isPending) return <LoadingPage />;
  if (query.isError) {
    if (query.error instanceof ApiError && [404, 422].includes(query.error.status))
      return <Empty icon={<Ship />} title="This shipment does not exist" action={<Link to="/shipments" className={buttonClass()}>All shipments</Link>}>The link may be old, or the shipment was removed.</Empty>;
    return <ErrorState error={query.error} retry={() => void query.refetch()} />;
  }
  return <Loaded shipment={query.data} embedded={given != null} />;
}

function Loaded({ shipment: s, embedded }: { shipment: Shipment; embedded: boolean }) {
  const canEdit = useCan("shipments");
  const actions = useShipmentActions(s.id);
  const [draft, setDraft] = useState<{ item: S["OutboxOut"]; title: string } | null>(null);
  const [problem, setProblem] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const ask = () => actions.requestDocuments.mutate(undefined, { onSuccess: (item) => setDraft({ item, title: "Ask for documents" }) });
  const update = () => actions.sendUpdate.mutate(undefined, { onSuccess: (item) => setDraft({ item, title: "Update for the customer" }) });
  const cancelled = s.status === "cancelled";
  const cut = cutoffNote(s.cutoffs);
  const [cutOpen, setCutOpen] = useState<boolean | null>(null);
  const copy = () => navigator.clipboard.writeText(asTable(s)).then(() => toast.success("Copied. Paste it into a spreadsheet or your other system."), () => toast.error("Could not copy"));
  const missing = s.documents.filter((d) => d.required && (d.status === "missing" || d.status === "rejected")).length;
  const clock = hasFreeTime(s) && <FreeTimePanel shipment={s} actions={actions} canEdit={canEdit} />;
  const documents = <DocumentsPanel shipment={s} actions={actions} canEdit={canEdit} onAsk={ask} asking={actions.requestDocuments.isPending} />;

  return (
    <div className="@container">
      <LaneHeader lane={shipmentLane({ ...s, exception: s.exception })}
        back={!embedded && <Link to="/shipments" className="-ml-1 inline-flex min-h-7 items-center gap-0.5 rounded-sm pr-1 hover:text-ink"><ChevronLeft className="size-4" aria-hidden />Shipments</Link>}
        title={`${s.origin ?? "Origin not known"} to ${s.destination ?? "destination not known"}`}
        meta={
          <>
            <Ref>{s.ref}</Ref>
            <Tag tone={SHIPMENT_STATUS[s.status].tone}>{SHIPMENT_STATUS[s.status].label}</Tag>
            {s.customer && <Link to={`/customers/${s.customer.id}`} className="link">{s.customer.name}</Link>}
            {s.thread_id && <Link to={`/inbox/${s.thread_id}`} className="link">Conversation</Link>}
          </>
        }
        actions={
          <>
            <CopyButton text={s.tracking_url}>Tracking link</CopyButton>
            {canEdit && !cancelled && <Button icon={<Mail className="size-4" />} loading={actions.sendUpdate.isPending} onClick={update}>Send update</Button>}
            {!canEdit && <Button onClick={copy}>Copy details</Button>}
            {canEdit && (
              <Menu trigger={<IconButton label="More actions"><MoreHorizontal /></IconButton>}>
                <MenuItem icon={<ClipboardCopy />} onSelect={copy}>Copy all details</MenuItem>
                {!s.exception && !cancelled && <MenuItem icon={<AlertOctagon />} onSelect={() => setProblem(true)}>Report a problem</MenuItem>}
                {!cancelled && (
                  <>
                    <MenuLabel>Set status by hand</MenuLabel>
                    {(["planned", "booked", "in_transit", "arrived", "customs", "delivered"] as const).map((status) => (
                      <MenuItem key={status} checked={s.status === status} onSelect={() => actions.patch.mutate({ status })}>{SHIPMENT_STATUS[status].label}</MenuItem>
                    ))}
                    <MenuSeparator />
                    <MenuItem danger icon={<Ban />} onSelect={() => setCancelling(true)}>Cancel shipment</MenuItem>
                  </>
                )}
                {cancelled && <MenuItem icon={<RotateCcw />} onSelect={() => actions.patch.mutate({ status: "planned" })}>Reopen shipment</MenuItem>}
              </Menu>
            )}
          </>
        }>
        <Arrival shipment={s} />
      </LaneHeader>
      {s.exception && <ProblemBanner shipment={s} actions={actions} canEdit={canEdit} onEdit={() => setProblem(true)} />}
      <PageBody className="max-w-[920px] pt-6">
        <div className="relief mb-8 px-5 py-2 md:px-8 md:py-4"><Journey shipment={s} actions={actions} canEdit={canEdit} /></div>
        {hasCutoffs(s) && <Fold title="Cut-offs" note={<span className={cut.tone}>{cut.text}</span>} open={cutOpen ?? cut.close} onOpenChange={setCutOpen}><Cutoffs shipment={s} actions={actions} canEdit={canEdit} /></Fold>}
        <Fold title="Documents" note={missing ? <span className="text-flag-text">{missing} missing</span> : s.documents.length ? "All here" : "None needed"}>{documents}</Fold>
        {clock && <Fold title="Free time" note={s.free_time ? <span className={freeTimeText(s.free_time).tone}>{freeTimeText(s.free_time).text}</span> : "Not set"}>{clock}</Fold>}
        <Fold title="Details" note={s.commodity}><div className="grid gap-x-12 gap-y-8 md:grid-cols-2 [&_h2]:mb-2 [&_h2]:text-base [&_h2]:text-muted"><Details shipment={s} actions={actions} canEdit={canEdit && !cancelled} /></div></Fold>
        <Fold title="Money"><MoneyPanel shipment={s} canEdit={canEdit} /></Fold>
        {s.files.length > 0 && <Fold title="Files" note={s.files.length}><div className="flex flex-wrap gap-2">{s.files.map((f) => <FileChip key={f.id} file={f} />)}</div></Fold>}
        <Fold title="Notes and history"><HistoryPanel id={s.id} actions={actions} canEdit={canEdit} /></Fold>
      </PageBody>
      {problem && <ProblemDialog shipment={s} actions={actions} onClose={() => setProblem(false)} />}
      <DraftDialog draft={draft?.item ?? null} title={draft?.title ?? ""} onClose={() => setDraft(null)} />
      <Confirm open={cancelling} onOpenChange={setCancelling} title={`Cancel ${s.ref}?`} action="Cancel shipment" pending={actions.patch.isPending}
        onConfirm={() => actions.patch.mutate({ status: "cancelled" }, { onSuccess: () => setCancelling(false) })}>
        The shipment stays on file and can be reopened. Nobody is told automatically: write to {s.customer?.name ?? "the customer"} and {s.partner?.company ?? "the vendor"} yourself.
      </Confirm>
    </div>
  );
}

/** The answer to the question every customer calls about. */
function Arrival({ shipment: s }: { shipment: Shipment }) {
  const landed = s.milestones.find((m) => m.code === "arrived")?.done_at;
  const day = landed ?? s.eta;
  if (!day || s.status === "cancelled") return null;
  const days = daysUntil(day.slice(0, 10));
  return (
    <div>
      <p className="text-sm text-muted">{landed ? "Arrived" : days < 0 ? "Should have arrived" : "Arrives"}</p>
      <p className="num font-head text-3xl">{fmtDate(day)}{!landed && days >= 0 && <span className="ml-3 font-sans text-lg font-normal tracking-normal text-muted">{days === 0 ? "today" : days === 1 ? "tomorrow" : `in ${days} days`}</span>}</p>
    </div>
  );
}

function ProblemBanner({ shipment: s, actions, canEdit, onEdit }: { shipment: Shipment; actions: ShipmentActions; canEdit: boolean; onEdit: () => void }) {
  return (
    <div role="status" className="mx-5 mt-8 flex max-w-[840px] flex-wrap items-center gap-x-4 gap-y-2 rounded-md bg-over-soft px-5 py-4 md:mx-auto">
      <AlertOctagon className="size-5 shrink-0 text-over" aria-hidden />
      <div className="min-w-0 flex-1 basis-60">
        <p className="break-words font-medium text-over">On hold: {s.exception}</p>
        <p className="text-sm">Reported {fmtAgo(s.exception_at)}. The customer sees that it is on hold, not why.</p>
      </div>
      {canEdit && (
        <div className="flex gap-2">
          <Button variant="ghost" size="sm" onClick={onEdit}>Edit</Button>
          <Button size="sm" loading={actions.patch.isPending} onClick={() => actions.patch.mutate({ exception: null })}>Problem solved</Button>
        </div>
      )}
    </div>
  );
}

const REASONS = ["Held by customs for inspection", "Vessel delayed", "Cargo rolled to the next vessel", "Documents rejected", "Cargo damaged", "Waiting for payment"];

function ProblemDialog({ shipment, actions, onClose }: { shipment: Shipment; actions: ShipmentActions; onClose: () => void }) {
  const [text, setText] = useState(shipment.exception ?? "");
  const save = () => actions.patch.mutate({ exception: text.trim() }, { onSuccess: onClose });
  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }} size="sm" title={shipment.exception ? "Change the problem" : "Report a problem"}
      description="Puts the shipment at the top of everyone's list until it is solved."
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" disabled={!text.trim()} loading={actions.patch.isPending} onClick={save}>{shipment.exception ? "Save" : "Put on hold"}</Button></>}>
      <Field label="What is wrong" hint="For your team. The customer only sees that it is on hold.">
        <Textarea rows={3} value={text} autoFocus maxLength={1000} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && text.trim()) save(); }} />
      </Field>
      {!shipment.exception && <div className="mt-3 flex flex-wrap gap-1.5">{REASONS.map((r) => <Button key={r} size="sm" onClick={() => setText(r)}>{r}</Button>)}</div>}
    </Dialog>
  );
}

function HistoryPanel({ id, actions, canEdit }: { id: number; actions: ShipmentActions; canEdit: boolean }) {
  const events = useShipmentEvents(id);
  return (
    <Panel title="History and notes">
      <div className="space-y-5">
        {canEdit && <NoteBox pending={actions.note.isPending} onAdd={(text) => actions.note.mutateAsync(text)} />}
        {events.isPending ? <div className="space-y-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-8" />)}</div>
          : events.isError ? <p className="text-sm text-over">{events.error.message}</p>
          : <History events={events.data} />}
      </div>
    </Panel>
  );
}

function LoadingPage() {
  return (
    <div role="status" aria-label="Loading shipment">
      <PageBody className="max-w-[920px] pt-10"><Skeleton className="h-11 w-96 max-w-full" /><Skeleton className="mb-12 mt-4 h-4 w-52" /><Skeleton className="mb-8 h-56 rounded-lg" /><Skeleton className="h-40 rounded-lg" /></PageBody>
    </div>
  );
}
