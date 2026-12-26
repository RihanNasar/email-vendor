import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Plus, Receipt } from "lucide-react";
import type { S } from "@/api/client";
import { useCan } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { daysUntil, fmtDate, fmtMoney, plural } from "@/lib/format";
import { useShortcuts } from "@/lib/shortcuts";
import { useDebounced } from "@/lib/use-debounced";
import { Button, Empty, ErrorState, PageHeader, SearchBox, Segmented, SkeletonRows } from "@/ui";
import { InvoiceSwitch } from "@/features/receivables/switch";
import { useInvoices, useOvercharges, type Filter } from "./data";
import { EdiUpload } from "./edi-upload";
import { InvoiceDetail } from "./invoice-detail";
import { NewInvoice } from "./new-invoice";
import { Summary } from "./summary";

const FILTERS: { value: Filter; label: string }[] = [
  { value: "check", label: "To check" }, { value: "flagged", label: "Flagged" }, { value: "disputed", label: "Disputed" },
  { value: "approved", label: "Approved" }, { value: "paid", label: "Paid" }, { value: "all", label: "All" },
];
const NONE: Record<Filter, { title: string; text: string }> = {
  check: { title: "Nothing to check", text: "Invoices that vendors email or upload appear here, already compared with what was agreed." },
  flagged: { title: "No differences found", text: "Every invoice so far matches the agreed rates." },
  disputed: { title: "No open queries", text: "Invoices you query with the vendor wait here for their answer." },
  approved: { title: "Nothing waiting to be paid", text: "Approved invoices wait here until you mark them as paid." },
  paid: { title: "Nothing paid yet", text: "Invoices you mark as paid are kept here." },
  all: { title: "No invoices yet", text: "Invoices that vendors email or upload appear here. You can also add one by hand." },
};
const PAGE = 100;
const MOST = 500; // the most the API gives at once

export function Invoices() {
  const id = Number(useParams().id) || null;
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const { search } = useLocation();
  const canEdit = useCan("invoices");
  const filter = FILTERS.find((f) => f.value === params.get("show"))?.value ?? "check";
  const q = params.get("q") ?? "";
  const [typed, setTyped] = useState(q);
  const [limit, setLimit] = useState(PAGE);
  const settled = useDebounced(typed.trim());
  const list = useInvoices(filter, q, limit);
  const over = useOvercharges();
  const rows = list.data?.items ?? [];

  const set = (changes: Record<string, string | null>, replace = false) =>
    setParams((now) => {
      const next = new URLSearchParams(now);
      for (const [key, value] of Object.entries(changes)) if (value) next.set(key, value); else next.delete(key);
      return next;
    }, { replace });
  useEffect(() => {
    if (settled !== q) set({ q: settled }, true);
    // Only what was typed moves the address, never the other way round.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settled]);

  const step = (by: number) => {
    const at = rows.findIndex((r) => r.id === id);
    const next = rows[at < 0 ? 0 : at + by];
    if (next) navigate({ pathname: `/invoices/${next.id}`, search });
  };
  useShortcuts({ j: () => step(1), k: () => step(-1) });
  const clear = () => { setTyped(""); set({ q: null }); };
  const numeric = (key: string) => Number(params.get(key)) || undefined;

  return (
    <div className="flex min-h-full flex-col lg:h-full">
      <div className={cn(id && "hidden lg:block")}>
        <PageHeader title="Invoices"
          meta={over.data && over.data.count > 0 && <span>Billed over the agreed rates: <span className="num font-medium text-over">{fmtMoney(Math.round(over.data.total), over.data.currency)}</span> on {plural(over.data.count, "invoice")}</span>}
          actions={canEdit && <><Button variant="ghost" onClick={() => set({ new: "edi" })}>EDI file</Button><Button variant={id ? "secondary" : "primary"} icon={<Plus className="size-4" />} onClick={() => set({ new: "1" })}><span>Add<span className="max-sm:hidden"> invoice</span></span></Button></>}>
          <InvoiceSwitch value="vendors" />
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <Segmented label="Which invoices" value={filter} onChange={(v) => { setLimit(PAGE); set({ show: v === "check" ? null : v }); }}
              options={FILTERS.map((f) => ({ ...f, count: f.value === "flagged" ? over.flagged : f.value === filter ? list.data?.total : undefined }))} />
            <SearchBox className="w-full sm:w-72" value={typed} onChange={setTyped} placeholder="Number, vendor or shipment" />
          </div>
        </PageHeader>
      </div>
      <div className="min-h-0 flex-1 lg:grid lg:grid-cols-[minmax(320px,400px)_minmax(0,1fr)]">
        <div className={cn("scroll-thin min-h-0 lg:overflow-y-auto lg:border-r", id && "hidden lg:block")}>
          {list.isPending ? <SkeletonRows rows={8} />
            : list.isError ? <ErrorState error={list.error} retry={() => void list.refetch()} />
            : !rows.length ? (q
              ? <Empty icon={<Receipt />} title="No invoice matches" action={<Button onClick={clear}>Clear the search</Button>}>Nothing found for "{q}" here.</Empty>
              : <Empty icon={<Receipt />} title={NONE[filter].title} action={filter !== "all" && <Button onClick={() => set({ show: "all" })}>Show all invoices</Button>}>{NONE[filter].text}</Empty>)
            : (
              <>
                <ul className={cn("transition-opacity", list.isPlaceholderData && "opacity-60")}>
                  {rows.map((r) => <li key={r.id}><InvoiceListRow row={r} selected={r.id === id} to={`/invoices/${r.id}${search}`} /></li>)}
                </ul>
                {list.data.total > rows.length && (
                  <p className="border-t border-line p-3 text-center text-sm text-muted">
                    {limit < MOST ? <Button onClick={() => setLimit(limit + PAGE)}>Show more ({list.data.total - rows.length} left)</Button> : `Showing the first ${rows.length} of ${list.data.total}.`}
                  </p>
                )}
              </>
            )}
        </div>
        <div className={cn("scroll-thin min-h-0 lg:overflow-y-auto", !id && "hidden lg:block")}>
          {id ? <InvoiceDetail id={id} back={`/invoices${search}`} /> : <Summary data={over.data} />}
        </div>
      </div>
      {canEdit && params.get("new") === "edi" && <EdiUpload vendorId={numeric("vendor")} onClose={() => set({ new: null, vendor: null }, true)} />}
      {canEdit && params.get("new") === "1" && <NewInvoice shipmentId={numeric("shipment")} vendorId={numeric("vendor")} onClose={() => set({ new: null, shipment: null, vendor: null }, true)} />}
    </div>
  );
}

function InvoiceListRow({ row, selected, to }: { row: S["InvoiceRow"]; selected: boolean; to: string }) {
  const link = useRef<HTMLAnchorElement>(null);
  useEffect(() => { if (selected) link.current?.scrollIntoView({ block: "nearest" }); }, [selected]);
  const days = row.due_on && row.status !== "paid" ? daysUntil(row.due_on) : null;
  const finding = row.findings[0];
  return (
    <Link ref={link} to={to} aria-current={selected || undefined} className={cn("block px-5 py-4 hover:bg-panel/60 focus-visible:ring-inset focus-visible:ring-offset-0", selected && "bg-panel hover:bg-panel")}>
      <span className="flex items-baseline justify-between gap-3">
        <span className="min-w-0 truncate font-medium">{row.partner.company}</span>
        <span className="num shrink-0 font-medium">{fmtMoney(row.total, row.currency)}</span>
      </span>
      <span className="mt-0.5 flex items-baseline justify-between gap-3 text-sm text-muted">
        <span className="min-w-0 truncate font-ref text-xs">{row.number}{row.shipment && `, ${row.shipment.ref}`}</span>
        {days != null && <span className={cn("num shrink-0", days < 0 && "text-over")}>{days < 0 ? `${plural(-days, "day")} late` : `Due ${fmtDate(row.due_on)}`}</span>}
      </span>
      {finding && <span className="num mt-1 block truncate text-sm text-over">{finding.kind === "duplicate" ? "Looks like a duplicate" : row.overcharge && row.overcharge > 0 ? `${fmtMoney(row.overcharge, row.currency)} over the agreed price` : "Needs a look"}</span>}
    </Link>
  );
}
