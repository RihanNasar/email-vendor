import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { FileText, Plus } from "lucide-react";
import { keys, useCanEdit, useMe } from "@/api/hooks";
import type { S } from "@/api/client";
import { plural } from "@/lib/format";
import { QUOTE_STAGE } from "@/lib/labels";
import { useDebounced } from "@/lib/use-debounced";
import { Button, Empty, ErrorState, PageBody, PageHeader, SearchBox, Segmented, Select, SkeletonRows } from "@/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useQuotes } from "./hooks";
import { NewQuoteDialog } from "./new-quote";
import { QuoteBoard } from "./quote-board";
import { QuoteList } from "./quote-list";
import { nextStep } from "./next-step";

type Row = S["QuoteRow"];
type StageFilter = "active" | Row["stage"] | "all";
type Sort = "due" | "newest" | "value";

const ACTIVE: Row["stage"][] = ["new", "sourcing", "quoted"];
const inStage = (row: Row, stage: StageFilter) => stage === "all" || (stage === "active" ? ACTIVE.includes(row.stage) : row.stage === stage);
const time = (value: string | null) => (value ? new Date(value).getTime() : Infinity);

const COMPARE: Record<Sort, (a: Row, b: Row) => number> = {
  // Finished quotes have a deadline too, but nobody is waiting on it.
  due: (a, b) => Number(!ACTIVE.includes(a.stage)) - Number(!ACTIVE.includes(b.stage)) || time(a.due_at) - time(b.due_at) || time(b.created_at) - time(a.created_at),
  newest: (a, b) => time(b.created_at) - time(a.created_at),
  value: (a, b) => (b.sell_total ?? b.best_offer ?? 0) - (a.sell_total ?? a.best_offer ?? 0),
};

export function Quotes() {
  const [params, setParams] = useSearchParams();
  const canEdit = useCanEdit();
  const me = useMe().data;
  const qc = useQueryClient();
  const set = (patch: Record<string, string | null>) =>
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      for (const [key, value] of Object.entries(patch)) if (value) next.set(key, value); else next.delete(key);
      return next;
    }, { replace: true });

  const board = params.get("view") === "board";
  const stage = (params.get("stage") ?? "active") as StageFilter;
  const sort = (params.get("sort") ?? "due") as Sort;
  const kind = params.get("kind") ?? "";
  const who = params.get("who") ?? "";
  const customerId = Number(params.get("customer")) || undefined;

  const [text, setText] = useState(params.get("q") ?? "");
  const q = useDebounced(text.trim());
  useEffect(() => { if (q !== (params.get("q") ?? "")) set({ q: q || null }); }); // the URL follows the box, never the other way

  const quotes = useQuotes(q, customerId);
  const base = me?.company.base_currency ?? "USD";
  const rows = (quotes.data?.items ?? [])
    .filter((r) => !kind || r.kind === kind)
    .filter((r) => !who || (who === "none" ? !r.owner : who === "act" ? nextStep(r).kind === "act" : r.owner?.id === me?.user.id));
  const count = (s: StageFilter) => rows.filter((r) => inStage(r, s)).length;
  const shown = rows.filter((r) => board || inStage(r, stage)).sort(COMPARE[sort] ?? COMPARE.due);
  const filtered = Boolean(q || kind || who || customerId || stage !== "active");
  const clear = () => { setText(""); set({ q: null, kind: null, who: null, customer: null, stage: null }); };
  const customerName = customerId && quotes.data?.items.find((r) => r.customer?.id === customerId)?.customer?.name;

  const options = [
    { value: "active", label: "Active" },
    ...ACTIVE.map((s) => ({ value: s, label: QUOTE_STAGE[s].label })),
    { value: "won", label: "Won" }, { value: "lost", label: "Lost" }, { value: "all", label: "All" },
  ].map((o) => ({ ...o, count: quotes.data ? count(o.value as StageFilter) : undefined })) as { value: StageFilter; label: string; count?: number }[];

  return (
    <>
      <PageHeader
        title="Quotes"
        meta={quotes.data ? <span>{plural(rows.filter((r) => ACTIVE.includes(r.stage) && nextStep(r).kind === "act").length, "quote needs", "quotes need")} something from you, {plural(rows.filter((r) => ACTIVE.includes(r.stage) && nextStep(r).kind === "wait").length, "is", "are")} waiting for someone else</span> : <span>Loading</span>}
        actions={
          <>
            <span className="hidden md:block">
              <Segmented label="View" value={board ? "board" : "list"} onChange={(v) => set({ view: v === "board" ? "board" : null })} options={[{ value: "list", label: "List" }, { value: "board", label: "Board" }]} />
            </span>
            {canEdit && <Button variant="primary" icon={<Plus className="size-4" />} onClick={() => set({ new: "1" })}>New quote</Button>}
          </>
        }
      >
        <div className="flex flex-wrap items-center gap-2">
          <SearchBox value={text} onChange={setText} placeholder="Search ref, customer, place or goods" className="w-full md:w-72" />
          <div className="grid w-full grid-cols-3 gap-2 md:flex md:w-auto">
            <Select aria-label="Whose quotes" value={who} onChange={(e) => set({ who: e.target.value || null })} className="md:w-36">
              <option value="">Everyone</option><option value="act">Needs us</option><option value="mine">Mine</option><option value="none">No owner</option>
            </Select>
            <Select aria-label="Kind of quote" value={kind} onChange={(e) => set({ kind: e.target.value || null })} className="md:w-32">
              <option value="">All kinds</option><option value="freight">Freight</option><option value="customs">Customs</option><option value="supply">Goods</option>
            </Select>
            <Select aria-label="Sort by" value={sort} onChange={(e) => set({ sort: e.target.value === "due" ? null : e.target.value })} className="md:w-40">
              <option value="due">Deadline first</option><option value="newest">Newest first</option><option value="value">Highest value</option>
            </Select>
          </div>
          {customerId && <Button size="sm" onClick={() => set({ customer: null })}>{customerName ? `Only ${customerName}` : "One customer"}: show all</Button>}
          <div className={board ? "max-w-full md:hidden" : "max-w-full"}>
            <Segmented label="Stage" value={stage} onChange={(v) => set({ stage: v === "active" ? null : v })} options={options} />
          </div>
        </div>
      </PageHeader>

      <PageBody>
        {quotes.isPending ? <div className="rounded border border-line bg-panel"><SkeletonRows rows={8} /></div>
          : quotes.isError ? <ErrorState error={quotes.error} retry={() => void quotes.refetch()} />
          : shown.length === 0 ? (
            <div className="rounded border border-line bg-panel">
              {filtered && (quotes.data.items.length > 0 || q || customerId)
                ? <Empty icon={<FileText />} title="No quotes match" action={<Button onClick={clear}>Clear the filters</Button>}>Try another word, or look at all stages.</Empty>
                : <Empty icon={<FileText />} title={quotes.data.total ? "Nothing active right now" : "No quotes yet"}
                    action={quotes.data.total ? <Button onClick={() => set({ stage: "all" })}>Show won and lost</Button> : canEdit && <Button variant="primary" onClick={() => set({ new: "1" })}>New quote</Button>}>
                    Requests that arrive by email appear here on their own. For a phone call or a WhatsApp message, paste it in and the details are read out for you.
                  </Empty>}
            </div>
          ) : (
            <>
              {board && <div className="hidden md:block"><QuoteBoard rows={shown} base={base} /></div>}
              <div className={board ? "md:hidden" : undefined}><QuoteList rows={board ? shown.filter((r) => inStage(r, stage)) : shown} base={base} /></div>
              {quotes.data.total > quotes.data.items.length && (
                <p className="mt-3 text-sm text-muted">Showing the newest {quotes.data.items.length} of {quotes.data.total}. Search to find older ones.</p>
              )}
            </>
          )}
      </PageBody>
      {canEdit && <NewQuoteDialog open={params.get("new") === "1"} onOpenChange={(open) => { set({ new: open ? "1" : null }); if (!open) void qc.invalidateQueries({ queryKey: keys.quotes }); }} />}
      {!canEdit && params.get("new") === "1" && <p className="sr-only" role="status">You can look at quotes but not create them.</p>}
    </>
  );
}

