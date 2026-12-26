import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, Bell, CheckCheck, Eye, FileText, Send, Undo2 } from "lucide-react";
import { ApiError, type S } from "@/api/client";
import { useCan } from "@/api/hooks";
import { DraftDialog } from "@/features/shipments/draft-dialog";
import { showAddress } from "@/lib/address";
import { cn } from "@/lib/cn";
import { daysUntil, fmtAgo, fmtDate, fmtMoney, plural } from "@/lib/format";
import { Button, buttonClass, Confirm, CopyButton, Dialog, Empty, ErrorState, Field, FileChip, Input, Ref, Route, Skeleton, Tag } from "@/ui";
import { useBill, useBillActions, type Bill } from "./data";
import { BillEditor } from "./editor";
import { Lines, Profit } from "./lines";

export const BILL_STATUS = { draft: { label: "Draft", tone: "neutral" }, open: { label: "Open", tone: "neutral" }, paid: { label: "Paid", tone: "clear" }, void: { label: "Cancelled", tone: "neutral" } } as const;

export function BillDetail({ id, back, onGone }: { id: number; back: string; onGone: () => void }) {
  const query = useBill(id);
  if (query.isPending) return <div className="space-y-4 p-4 md:p-6" role="status" aria-label="Loading invoice"><Skeleton className="h-8 w-56" /><Skeleton className="h-20" /><Skeleton className="h-56" /></div>;
  if (query.isError) return query.error instanceof ApiError && query.error.status === 404
    ? <Empty icon={<FileText />} title="This invoice does not exist" action={<Link to={back} className={buttonClass()}>All invoices</Link>} />
    : <ErrorState error={query.error} retry={() => void query.refetch()} />;
  return <Loaded key={`${id}${query.data.status}`} bill={query.data} back={back} onGone={onGone} />;
}

function Loaded({ bill, back, onGone }: { bill: Bill; back: string; onGone: () => void }) {
  const canEdit = useCan("invoices"), days = bill.due_on && bill.status === "open" ? daysUntil(bill.due_on) : null;
  return (
    <article className="flex min-h-full flex-col" aria-label={bill.number ?? "Draft invoice"}>
      <header className="mx-auto w-full max-w-[860px] px-5 pb-2 pt-6 md:px-8">
        <Link to={back} className="-ml-1 mb-1 inline-flex h-10 items-center gap-1.5 rounded px-1 text-sm link lg:hidden"><ArrowLeft className="size-4" aria-hidden />All invoices</Link>
        <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
          <div className="min-w-0">
            <h2 className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-2xl">{bill.number ?? "Invoice to send"}<Tag tone={bill.overdue ? "over" : BILL_STATUS[bill.status].tone} className="font-sans">{bill.overdue ? "Late" : BILL_STATUS[bill.status].label}</Tag></h2>
            <p className="mt-0.5">{bill.customer ? <Link to={`/customers/${bill.customer.id}`} className="link">{bill.who}</Link> : bill.who}</p>
          </div>
          {bill.status !== "draft" && <div className="sm:text-right"><p className="num font-head text-2xl">{fmtMoney(bill.total, bill.currency)}</p>
            <p className={cn("num text-sm", days != null && days < 0 ? "font-medium text-over" : bill.status === "paid" ? "text-clear" : "text-muted")}>{bill.status === "paid" ? `Paid on ${fmtDate(bill.paid_on)}` : bill.status === "void" ? bill.void_reason : `Due ${fmtDate(bill.due_on)}${days != null && days < 0 ? `, ${plural(-days, "day")} late` : ""}`}</p></div>}
        </div>
        {bill.shipment && <p className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1"><Ref to={`/shipments/${bill.shipment.id}`}>{bill.shipment.ref}</Ref><Route from={bill.shipment.origin} to={bill.shipment.destination} /></p>}
      </header>
      {bill.status === "draft" && canEdit ? <BillEditor bill={bill} onGone={onGone} /> : <Sent bill={bill} canEdit={canEdit} />}
    </article>
  );
}

function Sent({ bill, canEdit }: { bill: Bill; canEdit: boolean }) {
  const actions = useBillActions(bill.id);
  const [draft, setDraft] = useState<S["OutboxOut"] | null>(null), [asking, setAsking] = useState<"paid" | "cancel" | null>(null);
  const seen = bill.viewed_at ? `They opened it ${fmtAgo(bill.viewed_at)}` : bill.sent_at ? "They have not opened it yet" : null;
  return (
    <>
      <div className="mx-auto w-full max-w-[860px] flex-1 space-y-8 px-5 py-5 md:px-8">
        {bill.status === "open" && !bill.sent_at && <p className="rounded-md bg-flag-soft px-5 py-4 text-flag-text">It has a number, but it has not left yet. If the mail was stopped or failed, send it again.</p>}
        <Lines bill={bill} />
        {bill.profit && <Profit profit={bill.profit} />}
        <dl className="grid gap-x-10 gap-y-4 sm:grid-cols-2 [&_dt]:text-sm [&_dt]:text-muted">
          <div><dt>For</dt><dd className="whitespace-pre-line">{bill.bill_to}</dd></div>
          <div><dt>Sent to</dt><dd className="break-words">{bill.contact_email ? showAddress(bill.contact_email) : "Nobody"}{bill.sent_at && <span className="block text-sm text-muted">{fmtAgo(bill.sent_at)}{seen && `. ${seen}.`}</span>}</dd></div>
          {bill.reference && <div><dt>Their reference</dt><dd>{bill.reference}</dd></div>}
          {bill.note && <div><dt>Note on it</dt><dd className="whitespace-pre-line">{bill.note}</dd></div>}
        </dl>
        <div className="flex flex-wrap items-center gap-2">{bill.file && <FileChip file={bill.file} />}{bill.public_url && <><a href={bill.public_url} target="_blank" rel="noreferrer" className={buttonClass("ghost", "sm")}><Eye className="size-4" aria-hidden />See their page</a><CopyButton text={bill.public_url}>Copy link</CopyButton></>}</div>
      </div>
      {canEdit && bill.status !== "void" && (
        <footer className="sticky bottom-0 mx-auto flex w-full max-w-[860px] flex-wrap items-center gap-2 bg-ground px-5 py-4 md:px-8">
          {bill.status === "open" && <>
            {!bill.sent_at && <Button variant="primary" icon={<Send className="size-4" />} loading={actions.send.isPending} onClick={() => actions.send.mutate(null)}>Send it</Button>}
            {bill.overdue && bill.sent_at && <Button variant="primary" icon={<Bell className="size-4" />} loading={actions.remind.isPending} onClick={() => actions.remind.mutate(undefined, { onSuccess: setDraft })}>Remind them</Button>}
            <Button variant={bill.overdue || !bill.sent_at ? "secondary" : "primary"} icon={<CheckCheck className="size-4" />} onClick={() => setAsking("paid")}>They have paid</Button>
            <Button variant="ghost" className="ml-auto" onClick={() => setAsking("cancel")}>Cancel it</Button>
          </>}
          {bill.status === "paid" && <Button variant="ghost" icon={<Undo2 className="size-4" />} loading={actions.unpaid.isPending} onClick={() => actions.unpaid.mutate()}>It is not paid yet</Button>}
        </footer>
      )}
      <DraftDialog draft={draft} title={`Remind ${bill.who}`} onClose={() => setDraft(null)} />
      {asking === "paid" && <Paid pending={actions.paid.isPending} onClose={() => setAsking(null)} onPaid={(on) => actions.paid.mutate(on, { onSuccess: () => setAsking(null) })} />}
      {asking === "cancel" && <CancelBill number={bill.number!} pending={actions.cancel.isPending} onClose={() => setAsking(null)} onCancel={(why) => actions.cancel.mutate(why, { onSuccess: () => setAsking(null) })} />}
    </>
  );
}

function Paid({ pending, onClose, onPaid }: { pending: boolean; onClose: () => void; onPaid: (on: string) => void }) {
  const [on, setOn] = useState(() => new Date().toLocaleDateString("sv"));
  return <Dialog open onOpenChange={(o) => !o && onClose()} size="sm" title="They have paid" footer={<><Button variant="ghost" onClick={onClose}>Back</Button><Button variant="primary" disabled={!on} loading={pending} onClick={() => onPaid(on)}>Mark as paid</Button></>}><Field label="The money came in on"><Input type="date" value={on} onChange={(e) => setOn(e.target.value)} /></Field></Dialog>;
}

function CancelBill({ number, pending, onClose, onCancel }: { number: string; pending: boolean; onClose: () => void; onCancel: (why: string) => void }) {
  const [why, setWhy] = useState("");
  return (
    <Confirm open onOpenChange={(o) => !o && onClose()} title={`Cancel ${number}?`} action="Cancel the invoice" pending={pending} onConfirm={() => { if (why.trim()) onCancel(why.trim()); }}>
      <p>The number stays in your list as cancelled, so there is no gap. The customer is not told: write to them yourself.</p>
      <Field label="Why" className="mt-4"><Input autoFocus value={why} maxLength={255} onChange={(e) => setWhy(e.target.value)} /></Field>
    </Confirm>
  );
}
