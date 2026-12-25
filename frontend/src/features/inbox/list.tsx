import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Inbox as InboxIcon, Loader2, PenLine, RefreshCw, SearchX, X } from "lucide-react";
import { Link } from "react-router-dom";
import { call, client } from "@/api/client";
import { keys, useAction, useCanEdit, useMe, useRefresh } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { useDebounced } from "@/lib/use-debounced";
import { Button, buttonClass, Empty, ErrorState, IconButton, SearchBox, Skeleton } from "@/ui";
import { FilterButton, Views } from "./list-filters";
import { ListRow } from "./row";
import { VIEWS, type Filters, type useFilters, type useThreads } from "./use-inbox";

function CheckMail() {
  const refresh = useRefresh();
  const [checking, setChecking] = useState(false);
  const timer = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const sync = useAction({
    run: () => { setChecking(true); return call(client.POST("/api/v1/mail/sync")); },
    // The worker answers in its own time; look again shortly after asking.
    onDone: () => { timer.current = window.setTimeout(() => { setChecking(false); refresh(keys.threads); }, 4000); },
  });
  const busy = sync.isPending || (checking && !sync.isError);
  return <IconButton label={busy ? "Checking for new mail" : "Check mail now"} disabled={busy} onClick={() => sync.mutate()}><RefreshCw className={cn(busy && "animate-spin")} /></IconButton>;
}

/** Where each view was scrolled to, for coming back from another screen. */
const places = new Map<string, number>();

interface ListProps extends ReturnType<typeof useFilters> {
  list: ReturnType<typeof useThreads>;
  current: number | null;
  picked: Set<number>;
  onPick: (id: number, range: boolean) => void;
  bulk?: ReactNode;
  onCompose: () => void;
}

export function ThreadList({ list, current, picked, onPick, bulk, onCompose, filters, set, search }: ListProps) {
  const canEdit = useCanEdit();
  const [text, setText] = useState(filters.q);
  const settled = useDebounced(text.trim(), 250);
  const setRef = useRef(set);
  useEffect(() => { setRef.current = set; });
  useEffect(() => { setRef.current({ q: settled }); }, [settled]);

  const pane = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => { if (pane.current) pane.current.scrollTop = places.get(search) ?? 0; }, [search]);
  // Follow J and K when they move past the edge.
  useEffect(() => { pane.current?.querySelector('[aria-current="true"]')?.scrollIntoView({ block: "nearest" }); }, [current]);

  const more = useRef<HTMLDivElement>(null);
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = list;
  useEffect(() => {
    if (!more.current || !hasNextPage || isFetchingNextPage) return;
    const seen = new IntersectionObserver((entries) => { if (entries[0].isIntersecting) void fetchNextPage(); }, { root: pane.current, rootMargin: "400px" });
    seen.observe(more.current);
    return () => seen.disconnect();
  }, [hasNextPage, isFetchingNextPage, fetchNextPage, list.rows.length]);

  return (
    <>
      <header className="shrink-0 border-b border-line bg-panel">
        <div className="flex h-[52px] items-center gap-1 pl-4 pr-3">
          <h1 className="flex-1 text-2xl">Inbox</h1>
          <CheckMail />
          {canEdit && <Button size="sm" className="h-8" icon={<PenLine className="size-4" />} onClick={onCompose}>New mail</Button>}
        </div>
        <div className="flex gap-2 px-3 pb-2.5">
          <SearchBox value={text} onChange={setText} placeholder="Search mail" className="min-w-0 flex-1" />
          <FilterButton filters={filters} set={set} />
        </div>
        {bulk ?? <Views filters={filters} set={set} />}
      </header>
      <Only filters={filters} set={set} />
      <div ref={pane} onScroll={(e) => places.set(search, e.currentTarget.scrollTop)} className="scroll-thin min-h-0 flex-1 overflow-y-auto" aria-busy={list.isPending}>
        {list.isPending ? <Loading />
          : list.isError && !list.rows.length ? <ErrorState error={list.error} retry={() => void list.refetch()} />
          : !list.rows.length ? <NothingHere filters={filters} set={set} clearSearch={() => setText("")} />
          : (
            <ul>
              {list.rows.map((row) => (
                <ListRow key={row.id} row={row} view={filters.view} to={`/inbox/${row.id}${search}`} current={row.id === current}
                  picked={picked.has(row.id)} picking={picked.size > 0} onPick={canEdit ? onPick : undefined} />
              ))}
            </ul>
          )}
        {hasNextPage && <div ref={more} className="grid h-16 place-items-center">{isFetchingNextPage ? <Loader2 className="size-4 animate-spin text-muted" aria-label="Loading more" /> : <Button size="sm" variant="ghost" onClick={() => void fetchNextPage()}>Load more</Button>}</div>}
      </div>
    </>
  );
}

/** Shown when another screen linked here for one customer or vendor. */
function Only({ filters, set }: Pick<ReturnType<typeof useFilters>, "filters" | "set">) {
  const what = filters.customer_id ? "customer" : filters.partner_id ? "vendor" : null;
  if (!what) return null;
  return (
    <p className="flex shrink-0 items-center justify-between gap-2 border-b border-line bg-action-soft py-1 pl-4 pr-2 text-sm">
      Only mail with one {what}
      <Button size="sm" variant="ghost" icon={<X className="size-3.5" />} onClick={() => set({ customer: undefined, vendor: undefined })}>Show everyone</Button>
    </p>
  );
}

function NothingHere({ filters, set, clearSearch }: { filters: Filters; set: ReturnType<typeof useFilters>["set"]; clearSearch: () => void }) {
  const me = useMe().data;
  const narrowed = filters.q || filters.category || filters.label_id || filters.customer_id || filters.partner_id;
  const view = VIEWS.find((v) => v.value === filters.view)!;
  if (narrowed)
    return (
      <Empty icon={<SearchX />} title="No matches" action={<>
        {filters.view !== "all" && <Button onClick={() => set({ view: "all" })}>Look in all mail</Button>}
        <Button variant="ghost" onClick={() => { clearSearch(); set({ q: undefined, category: undefined, label: undefined, customer: undefined, vendor: undefined }); }}>Clear search and filters</Button>
      </>}>
        {filters.q ? `Nothing in ${view.label} matches "${filters.q}".` : `Nothing in ${view.label} matches these filters.`}
      </Empty>
    );
  if (me && !me.mailbox_connected && !me.has_data)
    return <Empty icon={<InboxIcon />} title="No mailbox yet" action={<Link to="/settings/mailbox" className={buttonClass("primary")}>Connect a mailbox</Link>}>Connect the address your customers write to and their mail appears here, sorted.</Empty>;
  return (
    <Empty icon={<InboxIcon />} title={view.empty} action={filters.view === "needs_reply" && <Button onClick={() => set({ view: "open" })}>See open conversations</Button>}>{view.hint}</Empty>
  );
}

const Loading = () => (
  <div role="status" aria-label="Loading conversations" className="divide-y divide-line">
    {Array.from({ length: 7 }, (_, i) => (
      <div key={i} className="space-y-2 py-3.5 pl-10 pr-4"><div className="flex justify-between"><Skeleton className="h-3.5 w-32" /><Skeleton className="h-3 w-10" /></div><Skeleton className="h-3.5 w-3/4" /><Skeleton className="h-3 w-full" /></div>
    ))}
  </div>
);
