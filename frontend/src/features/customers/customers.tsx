import { useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Building2, Plus } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { keys, useCan, useCompany } from "@/api/hooks";
import { parseSort, SortHeader, sortParam, sortRows, useUrlFilters, type Sort } from "@/features/vendors/table-tools";
import { cn } from "@/lib/cn";
import { fmtAgo, fmtDateTime, fmtMoney, fmtPct, plural } from "@/lib/format";
import { useDebounced } from "@/lib/use-debounced";
import { Button, Empty, ErrorState, PageBody, PageHeader, SearchBox, Select, SkeletonRows, Tooltip } from "@/ui";
import { CustomerForm } from "./customer-form";

type Row = S["CustomerRow"];

const SORT_BY: Record<string, (c: Row) => string | number | null> = {
  name: (c) => c.name.toLowerCase(),
  quotes: (c) => c.quotes,
  won: (c) => c.won,
  rate: (c) => c.win_rate_pct,
  shipments: (c) => c.active_shipments,
  revenue: (c) => c.revenue_base,
  contact: (c) => c.last_contact_at,
};
const SORTS: [string, string][] = [["-revenue", "Most revenue"], ["-contact", "Latest contact"], ["contact", "Quiet the longest"], ["-quotes", "Most quotes"], ["-rate", "Best win rate"], ["-shipments", "Most active shipments"], ["name", "Name"]];

export function Customers() {
  const [params, set] = useUrlFilters();
  const navigate = useNavigate();
  const canEdit = useCan("contacts");
  const q = params.get("q") ?? "";
  const sort = parseSort(params.get("sort"), "-revenue");
  const query = { q: useDebounced(q.trim()) || undefined, limit: 500 };
  const list = useQuery({
    queryKey: [...keys.customers, "list", query],
    queryFn: () => call(client.GET("/api/v1/customers", { params: { query } })),
    placeholderData: (previous) => previous,
  });
  const rows = useMemo(() => sortRows(list.data?.items ?? [], sort, SORT_BY), [list.data, sort]);
  const onSort = (next: Sort) => set({ sort: sortParam(next) });

  return (
    <>
      <PageHeader title="Customers" meta={list.data && <span>{plural(list.data.total, "customer")}{list.data.total > list.data.items.length && `, first ${list.data.items.length} shown. Search to narrow it down`}</span>}
        actions={canEdit && (rows.length > 0 || q) && <Button variant="primary" icon={<Plus className="size-4" />} onClick={() => set({ new: "1" })}>Add customer</Button>}>
        <div className="flex flex-wrap items-center gap-2">
          <SearchBox className="min-w-0 flex-1 basis-56 sm:max-w-72" value={q} onChange={(v) => set({ q: v })} placeholder="Search customers" />
          <Select className="w-44 md:hidden" aria-label="Sort by" value={sortParam(sort)} onChange={(e) => set({ sort: e.target.value })}>
            {SORTS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </Select>
        </div>
      </PageHeader>
      <PageBody className="p-0 md:p-6">
        <div className={cn("overflow-hidden border-line bg-panel md:rounded md:border", list.isPlaceholderData && "opacity-60 transition-opacity")}>
          {list.isPending ? <SkeletonRows rows={8} />
            : list.isError ? <ErrorState error={list.error} retry={() => void list.refetch()} />
            : !rows.length ? (q
              ? <Empty title="No customers match" action={<Button onClick={() => set({ q: null })}>Clear search</Button>}>Try part of the company name or email address.</Empty>
              : <Empty icon={<Building2 />} title="No customers yet" action={canEdit && <Button variant="primary" onClick={() => set({ new: "1" })}>Add customer</Button>}>Anyone who writes in for a quote is added here on their own. You can also add one yourself.</Empty>)
            : <CustomerRows rows={rows} sort={sort} onSort={onSort} />}
        </div>
      </PageBody>
      {params.get("new") && canEdit && <CustomerForm onClose={() => set({ new: null })} onSaved={(c) => window.setTimeout(() => navigate(`/customers/${c.id}`), 0)} />}
    </>
  );
}

function CustomerRows({ rows, sort, onSort }: { rows: Row[]; sort: Sort; onSort: (sort: Sort) => void }) {
  const navigate = useNavigate();
  const base = useCompany()?.base_currency ?? "USD";
  const head = { sort, onSort };
  return (
    <>
      <table className="data-table hidden md:table">
        <thead>
          <tr>
            <SortHeader id="name" {...head} className="!pl-4">Customer</SortHeader>
            <SortHeader id="quotes" descFirst right {...head}>Quotes</SortHeader>
            <SortHeader id="won" descFirst right {...head}>Won</SortHeader>
            <SortHeader id="rate" descFirst right {...head}>Win rate</SortHeader>
            <SortHeader id="shipments" descFirst right {...head}>Active shipments</SortHeader>
            <SortHeader id="revenue" descFirst right {...head}>Revenue, {base}</SortHeader>
            <SortHeader id="contact" descFirst {...head} className="!pl-6">Last contact</SortHeader>
          </tr>
        </thead>
        <tbody>
          {rows.map((c) => (
            <tr key={c.id} data-link onClick={(e) => { if (!(e.target as HTMLElement).closest("a")) navigate(`/customers/${c.id}`); }}>
              <td className="!h-[54px] max-w-[320px] !pl-4 leading-tight">
                <Link to={`/customers/${c.id}`} className="block truncate text-base font-medium hover:underline">{c.name}</Link>
                <span className="block truncate text-muted">{[c.contact_name, c.email].filter(Boolean).join(", ") || "No contact yet"}</span>
              </td>
              <td className="num text-right">{c.quotes}</td>
              <td className="num text-right">{c.won}</td>
              <td className="num text-right">{c.win_rate_pct == null ? <span className="text-muted">None decided</span> : fmtPct(c.win_rate_pct)}</td>
              <td className="num text-right">{c.active_shipments || <span className="text-muted">0</span>}</td>
              <td className="num text-right">{c.revenue_base ? <span className="font-medium">{fmtMoney(c.revenue_base, "", { cents: false }).trim()}</span> : <span className="text-muted">0</span>}</td>
              <td className="whitespace-nowrap !pl-6">{c.last_contact_at ? <Tooltip content={fmtDateTime(c.last_contact_at)}><time dateTime={c.last_contact_at}>{fmtAgo(c.last_contact_at)}</time></Tooltip> : <span className="text-muted">Never</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <ul className="divide-y divide-line md:hidden">
        {rows.map((c) => (
          <li key={c.id}>
            <Link to={`/customers/${c.id}`} className="flex items-start gap-3 px-4 py-3 active:bg-sunken focus-visible:ring-inset focus-visible:ring-offset-0">
              <span className="min-w-0 flex-1">
                <span className="block truncate text-md font-medium">{c.name}</span>
                <span className="block truncate text-sm text-muted">{c.quotes ? `${c.won} won of ${plural(c.quotes, "quote")}` : "No quotes yet"}{c.active_shipments > 0 && `, ${plural(c.active_shipments, "active shipment")}`}</span>
                <span className="block truncate text-sm text-muted">{c.last_contact_at ? `Last contact ${fmtAgo(c.last_contact_at)}` : c.email}</span>
              </span>
              {c.revenue_base > 0 && <span className="num shrink-0 font-medium">{fmtMoney(c.revenue_base, base, { cents: false })}</span>}
            </Link>
          </li>
        ))}
      </ul>
    </>
  );
}
