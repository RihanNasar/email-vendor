import { useDeferredValue, useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { FileUp, Plus, Star, Truck } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { keys, useAction, useCan } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { fmtHours, fmtPct, plural } from "@/lib/format";
import { MODE, PARTNER_KIND } from "@/lib/labels";
import { useDebounced } from "@/lib/use-debounced";
import { Button, Empty, ErrorState, IconButton, ModeIcon, PageBody, PageHeader, SearchBox, Segmented, Select, SkeletonRows, Tag, Tooltip } from "@/ui";
import { ImportDialog } from "./import-dialog";
import { ScoreBox } from "./scorecard";
import { parseSort, SortHeader, sortParam, sortRows, useUrlFilters, type Sort } from "./table-tools";
import { VendorForm } from "./vendor-form";
import { complianceWords, laneWords, priceWords } from "./words";

type Row = S["PartnerRow"];
type Kind = Row["kind"];

const URGENCY = { expired: 0, expiring: 1, unknown: 2, ok: 3 };
const SORT_BY: Record<string, (v: Row) => string | number | null> = {
  company: (v) => v.company.toLowerCase(),
  kind: (v) => PARTNER_KIND[v.kind],
  score: (v) => v.scorecard.score,
  answers: (v) => v.scorecard.response_rate_pct,
  ontime: (v) => v.scorecard.on_time_pct,
  price: (v) => v.scorecard.price_index,
  open: (v) => v.open_requests,
  paperwork: (v) => URGENCY[v.compliance],
};
const SORTS: [string, string][] = [["company", "Name"], ["-score", "Best score"], ["-answers", "Answers most"], ["-ontime", "Most on time"], ["price", "Cheapest"], ["-open", "Most open requests"], ["paperwork", "Paperwork running out"]];

export function Vendors() {
  const [params, set] = useUrlFilters();
  const navigate = useNavigate();
  const canEdit = useCan("contacts");
  const q = params.get("q") ?? "";
  const kind = (params.get("kind") as Kind | null) ?? undefined;
  const show = params.get("show") === "inactive" ? "inactive" : "active";
  const sort = parseSort(params.get("sort"), "company");
  const search = useDebounced(q.trim());
  const query = { q: search || undefined, kind, active: show === "active", limit: 500 };
  const list = useQuery({
    queryKey: [...keys.partners, "list", query],
    queryFn: () => call(client.GET("/api/v1/partners", { params: { query } })),
    placeholderData: (previous) => previous,
  });
  const rows = useDeferredValue(useMemo(() => sortRows(list.data?.items ?? [], sort, SORT_BY), [list.data, sort]));
  const filtered = Boolean(q || kind || show === "inactive");
  const onSort = (next: Sort) => set({ sort: next.key === "company" && !next.desc ? null : sortParam(next) });

  return (
    <>
      <PageHeader title="Vendors" meta={list.data && <span>{plural(list.data.total, show === "inactive" ? "inactive vendor" : "vendor")}{list.data.total > list.data.items.length && `, first ${list.data.items.length} shown. Search to narrow it down`}</span>}
        actions={canEdit && (rows.length > 0 || filtered) && <><Button icon={<FileUp className="size-4" />} onClick={() => set({ import: "1" })}>Import</Button><Button variant="primary" icon={<Plus className="size-4" />} onClick={() => set({ new: "1" })}>Add vendor</Button></>}>
        <div className="flex flex-wrap items-center gap-2">
          <SearchBox className="w-full sm:w-72" value={q} onChange={(v) => set({ q: v })} placeholder="Search vendors" />
          <Select className="min-w-0 flex-1 basis-32 sm:w-44 sm:flex-none sm:basis-auto" aria-label="Kind" value={kind ?? ""} onChange={(e) => set({ kind: e.target.value })}>
            <option value="">All kinds</option>
            {Object.entries(PARTNER_KIND).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
          </Select>
          <Select className="min-w-0 flex-1 basis-32 md:hidden" aria-label="Sort by" value={sortParam(sort)} onChange={(e) => set({ sort: e.target.value })}>
            {SORTS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </Select>
          <Segmented label="Active or inactive" value={show} onChange={(v) => set({ show: v === "active" ? null : v })} options={[{ value: "active", label: "Active" }, { value: "inactive", label: "Inactive" }]} />
        </div>
      </PageHeader>
      <PageBody className="p-0 md:p-6">
        <div className={cn("overflow-hidden border-line bg-panel md:rounded md:border", list.isPlaceholderData && "opacity-60 transition-opacity")}>
          {list.isPending ? <SkeletonRows rows={8} />
            : list.isError ? <ErrorState error={list.error} retry={() => void list.refetch()} />
            : !rows.length ? (
              filtered
                ? <Empty title="No vendors match" action={<Button onClick={() => set({ q: null, kind: null, show: null })}>Clear filters</Button>}>{show === "inactive" ? "Vendors you deactivate are kept here with their history." : "Try a shorter search or another kind."}</Empty>
                : <Empty icon={<Truck />} title="No vendors yet" action={canEdit && <><Button variant="primary" onClick={() => set({ new: "1" })}>Add vendor</Button><Button onClick={() => set({ import: "1" })}>Import a spreadsheet</Button></>}>Add the carriers, forwarders, brokers and suppliers you ask for rates. Their scores build up as they answer.</Empty>
            ) : (
              <>
                <VendorTable rows={rows} sort={sort} onSort={onSort} canEdit={canEdit} />
                <ul className="divide-y divide-line md:hidden">{rows.map((v) => <VendorItem key={v.id} vendor={v} />)}</ul>
              </>
            )}
        </div>
      </PageBody>
      {params.get("new") && canEdit && <VendorForm onClose={() => set({ new: null })} onSaved={(v) => window.setTimeout(() => navigate(`/vendors/${v.id}`), 0)} />}
      <ImportDialog open={Boolean(params.get("import")) && canEdit} onOpenChange={(open) => set({ import: open ? "1" : null })} />
    </>
  );
}

function PreferredStar({ vendor, canEdit }: { vendor: Row; canEdit: boolean }) {
  const toggle = useAction({ run: () => call(client.PATCH("/api/v1/partners/{partner_id}", { params: { path: { partner_id: vendor.id } }, body: { preferred: !vendor.preferred } })), refresh: [keys.partners] });
  const star = <Star className={cn(vendor.preferred ? "fill-action text-action" : "text-edge")} />;
  if (!canEdit) return vendor.preferred ? <Tooltip content="Preferred"><span className="grid size-7 place-items-center [&_svg]:size-[18px]"><Star className="fill-action text-action" aria-label="Preferred" /></span></Tooltip> : <span className="size-7" />;
  return <IconButton size="sm" loading={toggle.isPending} label={vendor.preferred ? `Stop preferring ${vendor.company}` : `Prefer ${vendor.company}`} aria-pressed={vendor.preferred} onClick={(e) => { e.stopPropagation(); toggle.mutate(); }}>{star}</IconButton>;
}

const Unknown = () => <span className="text-muted" aria-label="Not enough history">–</span>;

function VendorTable({ rows, sort, onSort, canEdit }: { rows: Row[]; sort: Sort; onSort: (sort: Sort) => void; canEdit: boolean }) {
  const navigate = useNavigate();
  const head = { sort, onSort };
  return (
    <table className="data-table hidden md:table">
      <thead>
        <tr>
          <SortHeader id="company" {...head} className="!pl-12">Company</SortHeader>
          <SortHeader id="kind" {...head}>Kind</SortHeader>
          <th scope="col" className="hidden xl:table-cell">Lanes</th>
          <SortHeader id="score" descFirst {...head}>Score</SortHeader>
          <SortHeader id="answers" descFirst {...head}>Answers</SortHeader>
          <SortHeader id="ontime" descFirst {...head} right>On time</SortHeader>
          <SortHeader id="price" {...head}>Price</SortHeader>
          <SortHeader id="open" descFirst {...head} right>Open</SortHeader>
          <SortHeader id="paperwork" {...head}>Paperwork</SortHeader>
        </tr>
      </thead>
      <tbody>
        {rows.map((v) => {
          const card = v.scorecard;
          const papers = complianceWords(v);
          return (
            <tr key={v.id} data-link onClick={(e) => { if (!(e.target as HTMLElement).closest("a,button")) navigate(`/vendors/${v.id}`); }}>
              <td className="!h-[54px] !pl-2">
                <div className="flex items-center gap-2">
                  <PreferredStar vendor={v} canEdit={canEdit} />
                  <span className="min-w-0 max-w-[220px] leading-tight">
                    <Link to={`/vendors/${v.id}`} className="block truncate text-base font-medium hover:underline">{v.company}</Link>
                    <span className="block truncate text-muted">{v.contact_name || v.email}</span>
                  </span>
                </div>
              </td>
              <td className="whitespace-nowrap">
                {PARTNER_KIND[v.kind]}
                {v.modes.length > 0 && <span className="mt-0.5 flex gap-1.5">{v.modes.map((m) => <Tooltip key={m} content={MODE[m]}><span><ModeIcon mode={m} className="size-3.5" /></span></Tooltip>)}</span>}
              </td>
              <td className="hidden max-w-[230px] xl:table-cell"><Lanes lanes={v.lanes} /></td>
              <td><ScoreBox card={card} /></td>
              <td className="num whitespace-nowrap">{card.response_rate_pct == null ? <Unknown /> : <>{fmtPct(card.response_rate_pct)}{card.median_response_hours != null && <span className="block text-muted">in {fmtHours(card.median_response_hours)}</span>}</>}</td>
              <td className="num text-right">{card.on_time_pct == null ? <Unknown /> : fmtPct(card.on_time_pct)}</td>
              <td className="max-w-[130px] leading-tight">{priceWords(card.price_index) ?? <Unknown />}</td>
              <td className="num text-right">{v.open_requests || <span className="text-muted">0</span>}</td>
              <td className="whitespace-nowrap">{papers.tone === "neutral" ? <span className="text-muted">{papers.text}</span> : papers.tone === "clear" ? <span className="text-clear">{papers.text}</span> : <Tag tone={papers.tone}>{papers.text}</Tag>}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function Lanes({ lanes }: { lanes: Row["lanes"] }) {
  if (!lanes.length) return <span className="text-muted">None listed</span>;
  const rest = lanes.length - 1;
  return (
    <Tooltip content={rest > 0 && <ul>{lanes.map((l, i) => <li key={i}>{laneWords(l)}</li>)}</ul>}>
      <span className="block leading-tight"><span className="block truncate">{laneWords(lanes[0])}</span>{rest > 0 && <span className="text-muted">and {plural(rest, "more lane")}</span>}</span>
    </Tooltip>
  );
}

function VendorItem({ vendor: v }: { vendor: Row }) {
  const card = v.scorecard;
  const papers = complianceWords(v);
  const facts = [card.response_rate_pct != null && `answers ${fmtPct(card.response_rate_pct)}`, card.on_time_pct != null && `on time ${fmtPct(card.on_time_pct)}`, card.price_index != null && priceWords(card.price_index)!.toLowerCase()].filter(Boolean).join(", ");
  return (
    <li>
      <Link to={`/vendors/${v.id}`} className="flex gap-3 px-4 py-3 active:bg-sunken focus-visible:ring-inset focus-visible:ring-offset-0">
        <span className="min-w-0 flex-1">
          <span className="flex items-center gap-1.5"><span className="truncate text-md font-medium">{v.company}</span>{v.preferred && <Star className="size-4 shrink-0 fill-action text-action" aria-label="Preferred" />}</span>
          <span className="block truncate text-sm text-muted">{PARTNER_KIND[v.kind]}{v.modes.length > 0 && `, ${v.modes.map((m) => MODE[m].toLowerCase()).join(", ")}`}{v.lanes.length > 0 && `, ${laneWords(v.lanes[0])}`}</span>
          <span className="mt-0.5 block text-sm">{facts ? facts[0].toUpperCase() + facts.slice(1) : <span className="text-muted">Not enough history</span>}</span>
          {(v.open_requests > 0 || papers.tone === "over" || papers.tone === "flag") && (
            <span className="mt-1.5 flex flex-wrap gap-1.5">
              {(papers.tone === "over" || papers.tone === "flag") && <Tag tone={papers.tone}>{papers.text}</Tag>}
              {v.open_requests > 0 && <Tag>{plural(v.open_requests, "open request")}</Tag>}
            </span>
          )}
        </span>
        {card.score != null && <ScoreBox card={card} />}
      </Link>
    </li>
  );
}
