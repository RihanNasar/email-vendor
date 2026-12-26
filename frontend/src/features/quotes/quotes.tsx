import { cn } from "@/lib/cn";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { FileText, Plus, SlidersHorizontal } from "lucide-react";
import { keys, useCan, useMe } from "@/api/hooks";
import type { S } from "@/api/client";
import { QUOTE_STAGE } from "@/lib/labels";
import { useDebounced } from "@/lib/use-debounced";
import { Button, Empty, ErrorState, Figures, Field, PageBody, PageHeader, Popover, SearchBox, Segmented, Select, SkeletonRows } from "@/ui";
import type { Figure } from "@/ui/page";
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
  const canEdit = useCan("quotes");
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
  const shown = rows.filter((r) => board || inStage(r, stage)).sort(COMPARE[sort] ?? COMPARE.due);
  const filtered = Boolean(q || kind || who || customerId || stage !== "active");
  const clear = () => { setText(""); set({ q: null, kind: null, who: null, customer: null, stage: null }); };
  const customerName = customerId && quotes.data?.items.find((r) => r.customer?.id === customerId)?.customer?.name;

  // The stages in between are columns on the board; a link that names one still works.
  const options = ([["active", "Active"], ...(stage !== "active" && ACTIVE.includes(stage as Row["stage"]) ? [[stage, QUOTE_STAGE[stage as Row["stage"]].label]] : []), ["won", "Won"], ["lost", "Lost"], ["all", "All"]] as [StageFilter, string][])
    .map(([value, label]) => ({ value, label }));
  // Counted over everything, so they stand still while the list below is narrowed.
  const every = quotes.data?.items ?? [], live = every.filter((r) => ACTIVE.includes(r.stage)), ours = live.filter((r) => nextStep(r).kind === "act").length;
  const won = every.filter((r) => r.stage === "won"), lost = every.filter((r) => r.stage === "lost"), decided = won.length + lost.length;
  const figures: Figure[] = [
    { label: "Need you", value: ours, note: who === "act" ? "Press to see all again" : "Press to see only these", tone: ours ? "flag" : undefined, onClick: () => set({ who: who === "act" ? null : "act" }) },
    { label: "Waiting for vendors", value: live.filter((r) => !r.sent_at && r.asked_count > r.offer_count).length, note: "Asked, not all answered" },
    { label: "With the customer", value: live.filter((r) => r.sent_at).length, note: "Sent, no answer yet" },
    { label: "Won so far", value: decided ? `${won.length} of ${decided}` : "–", note: "Of the ones decided", onClick: () => set({ stage: "won" }) },
  ];
  const narrowed = [who, kind, sort !== "due"].filter(Boolean).length;

  return (
    <>
      <PageHeader
        title="Quotes"
        meta={<span>From the first question to the answer</span>}
        actions={
          <>
            {canEdit && <Button variant="primary" icon={<Plus className="size-4" />} onClick={() => set({ new: "1" })}>New<span className="-ml-1 hidden sm:inline">quote</span></Button>}
          </>
        }
      >
        <div className="flex flex-wrap items-center gap-2">
          <Segmented label="Stage" value={stage} onChange={(v) => set({ stage: v === "active" ? null : v })} options={options} />
          <SearchBox value={text} onChange={setText} placeholder="Search quotes" className="min-w-40 flex-1 md:ml-auto md:max-w-56" />
          <Popover align="end" className="w-64 space-y-4 p-5" trigger={<Button aria-label={narrowed ? `Filter, ${narrowed} on` : "Filter"} icon={<SlidersHorizontal className="size-4" />}>{narrowed || null}</Button>}>
            <Field label="Whose"><Select value={who} onChange={(e) => set({ who: e.target.value || null })}>
              <option value="">Everyone</option><option value="act">Needs us</option><option value="mine">Mine</option><option value="none">No owner</option>
            </Select></Field>
            <Field label="Kind"><Select value={kind} onChange={(e) => set({ kind: e.target.value || null })}>
              <option value="">All kinds</option><option value="freight">Freight</option><option value="customs">Customs</option><option value="supply">Goods</option>
            </Select></Field>
            <Field label="Order"><Select value={sort} onChange={(e) => set({ sort: e.target.value === "due" ? null : e.target.value })}>
              <option value="due">By deadline</option><option value="newest">Newest</option><option value="value">By value</option>
            </Select></Field>
            <Button size="sm" className="hidden md:inline-flex" onClick={() => set({ view: board ? null : "board" })}>{board ? "Show as a list" : "Show as a board"}</Button>
          </Popover>
          {customerId && <Button size="sm" onClick={() => set({ customer: null })}>{customerName ? `Only ${customerName}` : "One customer"}: show all</Button>}
        </div>
      </PageHeader>

      <PageBody>
        {quotes.isPending ? <div className="card"><SkeletonRows rows={8} /></div>
          : quotes.isError ? <ErrorState error={quotes.error} retry={() => void quotes.refetch()} />
          : shown.length === 0 ? (
            <div className="card">
              {filtered && (quotes.data.items.length > 0 || q || customerId)
                ? <Empty icon={<FileText />} title="No quotes match" action={<Button onClick={clear}>Clear the filters</Button>}>Try another word, or look at all stages.</Empty>
                : <Empty icon={<FileText />} example={quotes.data.total ? undefined : [["Najd Home", "Shanghai to Jeddah, 2 x 40HC", "3 offers in, pick one", "USD 4,475"], ["Tamkeen", "Foshan to Riyadh", "Weight is missing, question written", "Due 14:00"], ["Bluepeak Medical", "Mumbai to Dubai, by air", "Written, approve to send", "USD 1,775"]]}
                    title={quotes.data.total ? "Nothing active right now" : "No quotes yet"}
                    action={quotes.data.total ? <Button onClick={() => set({ stage: "all" })}>Show won and lost</Button> : canEdit && <Button variant="primary" onClick={() => set({ new: "1" })}>New quote</Button>}>
                    Requests that arrive by email appear here on their own. For a phone call or a WhatsApp message, paste it in and the details are read out for you.
                  </Empty>}
            </div>
          ) : (
            <>
              {!board && stage === "active" && !q && !customerId && <Figures items={figures} />}
              {board && <div className="hidden md:block"><QuoteBoard rows={shown} base={base} /></div>}
              <div className={cn(board ? "md:hidden" : "card")}><QuoteList rows={board ? shown.filter((r) => inStage(r, stage)) : shown} base={base} /></div>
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

