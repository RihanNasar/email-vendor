import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Plus, Receipt } from "lucide-react";
import type { S } from "@/api/client";
import { useCan, useCustomers } from "@/api/hooks";
import { useShipments } from "@/features/shipments/data";
import { cn } from "@/lib/cn";
import { daysUntil, fmtDate, fmtMoney, plural } from "@/lib/format";
import { useDebounced } from "@/lib/use-debounced";
import { Button, Dialog, Empty, ErrorState, Field, PageHeader, SearchBox, Segmented, Select, SkeletonRows } from "@/ui";
import { BillDetail } from "./bill";
import { useBills, useMakeBill, useOwed, type View } from "./data";
import { InvoiceSwitch } from "./switch";

const VIEWS: { value: View; label: string }[] = [{ value: "draft", label: "To send" }, { value: "open", label: "Open" }, { value: "overdue", label: "Late" }, { value: "paid", label: "Paid" }, { value: "all", label: "All" }];
const NONE: Record<View, { title: string; text: string }> = {
  draft: { title: "Nothing to send", text: "When a job is delivered, its invoice is prepared here from the price the customer accepted." },
  open: { title: "Nobody owes you anything", text: "Invoices you send wait here until the money is in." },
  overdue: { title: "Nobody is late", text: "An invoice shows up here the day after it was to be paid." },
  paid: { title: "Nothing paid yet", text: "Invoices you mark as paid are kept here." },
  all: { title: "No invoices yet", text: "Make the first one from a shipment, or for a customer." },
};

export function CustomerInvoices() {
  const id = Number(useParams().id) || null, { search } = useLocation(), navigate = useNavigate();
  const [params, setParams] = useSearchParams(), canEdit = useCan("invoices");
  const view = VIEWS.find((v) => v.value === params.get("show"))?.value ?? "draft", q = params.get("q") ?? "";
  const [typed, setTyped] = useState(q), [limit, setLimit] = useState(100), settled = useDebounced(typed.trim());
  const list = useBills(view, q, limit), owed = useOwed().data, rows = list.data?.items ?? [];
  const set = (changes: Record<string, string | null>, replace = false) => setParams((now) => {
    const next = new URLSearchParams(now);
    for (const [key, value] of Object.entries(changes)) if (value) next.set(key, value); else next.delete(key);
    return next;
  }, { replace });
  useEffect(() => {
    if (settled !== q) set({ q: settled }, true);
    // Only what was typed moves the address, never the other way round.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settled]);
  return (
    <div className="flex min-h-full flex-col lg:h-full">
      <div className={cn(id && "hidden lg:block")}>
        <PageHeader title="Invoices"
          meta={owed && owed.count > 0 && <span>Customers owe you <span className="num font-medium text-ink">{fmtMoney(owed.open, owed.currency)}</span>{owed.overdue_count > 0 && <>, <span className="num font-medium text-over">{fmtMoney(owed.overdue, owed.currency)} late</span></>}{owed.left_out > 0 && `, and ${owed.left_out} without an exchange rate`}</span>}
          actions={canEdit && <Button variant={id ? "secondary" : "primary"} icon={<Plus className="size-4" />} onClick={() => set({ new: "1" })}>New<span className="max-sm:hidden"> invoice</span></Button>}>
          <InvoiceSwitch value="customers" />
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <Segmented label="Which invoices" value={view} onChange={(v) => { setLimit(100); set({ show: v === "draft" ? null : v }); }} options={VIEWS.map((v) => ({ ...v, count: v.value === "overdue" ? owed?.overdue_count || undefined : v.value === view ? list.data?.total : undefined }))} />
            <SearchBox className="w-full sm:w-64" value={typed} onChange={setTyped} placeholder="Number, customer or shipment" />
          </div>
        </PageHeader>
      </div>
      <div className="min-h-0 flex-1 lg:grid lg:grid-cols-[minmax(320px,400px)_minmax(0,1fr)]">
        <div className={cn("scroll-thin min-h-0 lg:overflow-y-auto lg:border-r", id && "hidden lg:block")}>
          {list.isPending ? <SkeletonRows rows={8} /> : list.isError ? <ErrorState error={list.error} retry={() => void list.refetch()} />
            : !rows.length ? (q
              ? <Empty icon={<Receipt />} title="No invoice matches" action={<Button onClick={() => { setTyped(""); set({ q: null }); }}>Clear the search</Button>}>Nothing found for "{q}" here.</Empty>
              : <Empty icon={<Receipt />} title={NONE[view].title} action={view !== "all" && <Button onClick={() => set({ show: "all" })}>Show all invoices</Button>}>{NONE[view].text}</Empty>)
            : <>
              <ul className={cn("transition-opacity", list.isPlaceholderData && "opacity-60")}>{rows.map((r) => <li key={r.id}><Row row={r} selected={r.id === id} to={`/invoices/customers/${r.id}${search}`} /></li>)}</ul>
              {list.data.total > rows.length && <p className="p-3 text-center"><Button onClick={() => setLimit(Math.min(500, limit + 100))}>Show more ({list.data.total - rows.length} left)</Button></p>}
            </>}
        </div>
        <div className={cn("scroll-thin min-h-0 lg:overflow-y-auto", !id && "hidden lg:block")}>
          {id ? <BillDetail id={id} back={`/invoices/customers${search}`} onGone={() => navigate(`/invoices/customers${search}`)} /> : rows.length > 0 && <Empty icon={<Receipt />} title="Choose an invoice" />}
        </div>
      </div>
      {canEdit && params.get("new") === "1" && <NewBill shipmentId={Number(params.get("shipment")) || undefined} customerId={Number(params.get("customer")) || undefined} onClose={() => set({ new: null, shipment: null, customer: null }, true)} />}
    </div>
  );
}

function Row({ row, selected, to }: { row: S["CustomerInvoiceRow"]; selected: boolean; to: string }) {
  const days = row.due_on && row.status === "open" ? daysUntil(row.due_on) : null;
  return (
    <Link to={to} aria-current={selected || undefined} className={cn("block px-5 py-4 hover:bg-panel/60 focus-visible:ring-inset focus-visible:ring-offset-0", selected && "bg-panel hover:bg-panel")}>
      <span className="flex items-baseline justify-between gap-3"><span className="min-w-0 truncate font-medium">{row.who}</span><span className={cn("num shrink-0 font-medium", row.status === "void" && "text-muted line-through")}>{fmtMoney(row.total, row.currency)}</span></span>
      <span className="mt-0.5 flex items-baseline justify-between gap-3 text-sm text-muted">
        <span className="min-w-0 truncate font-ref text-xs">{[row.number ?? "Draft", row.shipment?.ref].filter(Boolean).join(", ")}</span>
        <span className={cn("num shrink-0", days != null && days < 0 && "text-over")}>{days != null ? (days < 0 ? `${plural(-days, "day")} late` : `Due ${fmtDate(row.due_on)}`) : row.status === "paid" ? `Paid ${fmtDate(row.paid_on)}` : row.status === "void" ? "Cancelled" : ""}</span>
      </span>
    </Link>
  );
}

function NewBill({ shipmentId, customerId, onClose }: { shipmentId?: number; customerId?: number; onClose: () => void }) {
  const navigate = useNavigate();
  const jobs = useShipments({ view: "all", limit: 300 }).data?.items ?? [], customers = useCustomers({ limit: 500 }).data?.items ?? [];
  const [picked, setPicked] = useState(shipmentId ? `s${shipmentId}` : customerId ? `c${customerId}` : "");
  const make = useMakeBill((bill) => { onClose(); navigate(`/invoices/customers/${bill.id}`); });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="New invoice" size="sm" footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" disabled={!picked} loading={make.isPending} onClick={() => make.mutate(picked.startsWith("s") ? { shipment_id: Number(picked.slice(1)) } : { customer_id: Number(picked.slice(1)) })}>Prepare it</Button></>}>
      <Field label="What is it for?" hint="For a shipment, the price the customer accepted is filled in.">
        <Select value={picked} onChange={(e) => setPicked(e.target.value)}>
          <option value="" disabled>Choose a shipment or a customer</option>
          <optgroup label="Shipments">{jobs.map((s) => <option key={s.id} value={`s${s.id}`}>{[s.ref, s.customer?.name ?? s.contact_name, [s.origin, s.destination].filter(Boolean).join(" to ")].filter(Boolean).join(", ")}</option>)}</optgroup>
          <optgroup label="Customers">{customers.map((c) => <option key={c.id} value={`c${c.id}`}>{c.name}</option>)}</optgroup>
        </Select>
      </Field>
    </Dialog>
  );
}
