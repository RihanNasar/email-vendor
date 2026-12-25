import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, Check, CheckCheck, FileText, MessageSquareWarning, Undo2 } from "lucide-react";
import { ApiError, fileUrl, type S } from "@/api/client";
import { useCanEdit } from "@/api/hooks";
import { useShipments } from "@/features/shipments/data";
import { DraftDialog } from "@/features/shipments/draft-dialog";
import { cn } from "@/lib/cn";
import { daysUntil, fmtDate, fmtMoney, plural } from "@/lib/format";
import { INVOICE_STATUS } from "@/lib/labels";
import { Button, buttonClass, Empty, ErrorState, FileChip, Ref, Route, Select, Skeleton, Tag } from "@/ui";
import { CompareTable } from "./compare-table";
import { useInvoice, useInvoiceActions } from "./data";

type Invoice = S["InvoiceOut"];

export function InvoiceDetail({ id, back }: { id: number; back: string }) {
  const query = useInvoice(id);
  if (query.isPending) return <div className="space-y-4 p-4 md:p-6" role="status" aria-label="Loading invoice"><Skeleton className="h-8 w-56" /><Skeleton className="h-20" /><Skeleton className="h-56" /></div>;
  if (query.isError) {
    if (query.error instanceof ApiError && query.error.status === 404)
      return <Empty icon={<FileText />} title="This invoice does not exist" action={<Link to={back} className={buttonClass()}>All invoices</Link>} />;
    return <ErrorState error={query.error} retry={() => void query.refetch()} />;
  }
  return <Loaded key={id} invoice={query.data} back={back} />;
}

function Loaded({ invoice, back }: { invoice: Invoice; back: string }) {
  const canEdit = useCanEdit();
  const { patch, dispute } = useInvoiceActions(invoice.id);
  const [draft, setDraft] = useState<S["OutboxOut"] | null>(null);
  const { status } = invoice;
  const flagged = invoice.findings.length > 0;
  const busy = patch.isPending || dispute.isPending;
  const set = (next: Invoice["status"]) => patch.mutate({ status: next });
  const query = flagged && (
    <Button icon={<MessageSquareWarning className="size-4" />} variant={status === "received" ? "primary" : "secondary"} loading={dispute.isPending} disabled={busy}
      onClick={() => dispute.mutate(undefined, { onSuccess: setDraft })}>
      {status === "disputed" ? "Write to them again" : "Query it"}
    </Button>
  );

  return (
    <article className="flex min-h-full flex-col" aria-label={`Invoice ${invoice.number}`}>
      <header className="border-b border-line bg-panel px-4 py-4 md:px-6">
        <Link to={back} className="-ml-1 mb-1 inline-flex h-10 items-center gap-1.5 rounded px-1 text-sm font-medium text-action hover:underline lg:hidden"><ArrowLeft className="size-4" aria-hidden />All invoices</Link>
        <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
          <div className="min-w-0">
            <h2 className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-2xl"><span className="break-all">{invoice.number}</span><Tag tone={INVOICE_STATUS[status].tone} className="font-sans">{INVOICE_STATUS[status].label}</Tag></h2>
            <p className="mt-0.5"><Link to={`/vendors/${invoice.partner.id}`} className="text-action hover:underline">{invoice.partner.company}</Link></p>
          </div>
          <div className="sm:text-right">
            <p className="num font-head text-2xl font-semibold">{fmtMoney(invoice.total, invoice.currency)}</p>
            <DueNote invoice={invoice} />
          </div>
        </div>
      </header>

      <div className="flex-1 space-y-6 p-4 md:p-6">
        <Verdict invoice={invoice} />
        <section aria-label="Charges"><CompareTable invoice={invoice} /></section>
        <section>
          <h3 className="mb-1.5 text-lg">Shipment</h3>
          {invoice.shipment
            ? <p className="flex flex-wrap items-center gap-x-3 gap-y-1"><Ref to={`/shipments/${invoice.shipment.id}`}>{invoice.shipment.ref}</Ref><Route from={invoice.shipment.origin} to={invoice.shipment.destination} /></p>
            : <LinkShipment vendorId={invoice.partner.id} disabled={!canEdit || busy || status === "paid"} onPick={(shipment_id) => patch.mutate({ shipment_id })} />}
        </section>
        {invoice.note && <section><h3 className="mb-1 text-lg">Note</h3><p className="whitespace-pre-wrap">{invoice.note}</p></section>}
        {invoice.file && <InvoiceFile file={invoice.file} />}
      </div>

      {canEdit && (
        <footer className="sticky bottom-0 flex flex-wrap items-center gap-2 border-t border-line bg-panel px-4 py-3 md:px-6">
          {status === "received" && (
            <>
              {query}
              <Button variant={flagged ? "secondary" : "primary"} icon={<Check className="size-4" />} loading={patch.isPending} disabled={busy} onClick={() => set("approved")}>{flagged ? "Approve anyway" : "Approve"}</Button>
            </>
          )}
          {status === "disputed" && <><Button variant="primary" icon={<Check className="size-4" />} loading={patch.isPending} disabled={busy} onClick={() => set("approved")}>Settled, approve it</Button>{query}</>}
          {status === "approved" && <><Button variant="primary" icon={<CheckCheck className="size-4" />} loading={patch.isPending} disabled={busy} onClick={() => set("paid")}>Mark as paid</Button>{query}</>}
          {status === "paid" && <Button variant="ghost" icon={<Undo2 className="size-4" />} loading={patch.isPending} disabled={busy} onClick={() => set("approved")}>It is not paid yet</Button>}
        </footer>
      )}
      <DraftDialog draft={draft} title={`Query ${invoice.number}`} onClose={() => setDraft(null)} />
    </article>
  );
}

function DueNote({ invoice }: { invoice: Invoice }) {
  if (invoice.paid_at) return <p className="text-sm text-clear">Paid on {fmtDate(invoice.paid_at)}</p>;
  if (!invoice.due_on) return <p className="text-sm text-muted">No due date</p>;
  const days = daysUntil(invoice.due_on);
  return (
    <p className={cn("num text-sm", days < 0 ? "font-medium text-over" : "text-muted")}>
      Due {fmtDate(invoice.due_on)}{days < 0 ? `, ${plural(-days, "day")} late` : days === 0 ? ", today" : days <= 14 ? `, in ${plural(days, "day")}` : ""}
    </p>
  );
}

/** The result of the check in a sentence, before any table. */
function Verdict({ invoice }: { invoice: Invoice }) {
  const over = invoice.overcharge ?? 0;
  if (!invoice.findings.length) {
    const checked = invoice.expected_total != null;
    return (
      <div className={cn("flex items-start gap-3 rounded border px-3.5 py-3", checked ? "border-clear/40 bg-clear-soft" : "border-line bg-sunken")}>
        <span aria-hidden className={cn("grid size-5 shrink-0 place-items-center rounded-sm border-2", checked ? "border-clear text-clear" : "border-dashed border-edge")}>{checked && <Check className="size-3.5" strokeWidth={3} />}</span>
        <p>{checked ? "Everything billed matches the agreed rate." : invoice.shipment ? "There is no agreed rate on this shipment, so the amounts could not be checked." : "This invoice is not linked to a shipment, so the amounts could not be checked. Link it below."}</p>
      </div>
    );
  }
  return (
    <div className="rounded border border-over/40 bg-over-soft px-3.5 py-3">
      <p className="font-head text-xl font-semibold text-over">{over > 0 ? `${fmtMoney(over, invoice.currency)} more than agreed` : "This needs a look before you pay it"}</p>
      <ul className="mt-1.5 space-y-1">{invoice.findings.map((f, i) => <li key={i}>{f.message}</li>)}</ul>
    </div>
  );
}

function LinkShipment({ vendorId, disabled, onPick }: { vendorId: number; disabled: boolean; onPick: (id: number) => void }) {
  const theirs = useShipments({ view: "all", partner_id: vendorId, limit: 200 }).data?.items ?? [];
  const rest = useShipments({ view: "all", limit: 200 }).data?.items.filter((s) => !theirs.some((t) => t.id === s.id)) ?? [];
  const option = (s: S["ShipmentRow"]) => <option key={s.id} value={s.id}>{s.ref}: {s.origin ?? "?"} to {s.destination ?? "?"}</option>;
  return (
    <Select className="max-w-md" value="" disabled={disabled} aria-label="Link to a shipment" onChange={(e) => onPick(Number(e.target.value))}>
      <option value="" disabled>Not linked. Choose the shipment it is for</option>
      {theirs.length > 0 && <optgroup label="With this vendor">{theirs.map(option)}</optgroup>}
      {rest.length > 0 && <optgroup label="Others">{rest.map(option)}</optgroup>}
    </Select>
  );
}

function InvoiceFile({ file }: { file: S["FileOut"] }) {
  const image = /^image\/(png|jpeg|gif|webp)$/.test(file.content_type);
  return (
    <section>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5"><h3 className="text-lg">As received</h3><FileChip file={file} /></div>
      {file.content_type === "application/pdf" && <iframe src={fileUrl(file)} title={file.filename} loading="lazy" className="hidden h-[560px] w-full rounded border border-line bg-white md:block" />}
      {image && <img src={fileUrl(file)} alt={file.filename} loading="lazy" className="max-h-[560px] max-w-full rounded border border-line bg-white" />}
    </section>
  );
}
