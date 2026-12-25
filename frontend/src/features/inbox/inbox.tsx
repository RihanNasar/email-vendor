import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Mail } from "lucide-react";
import { call, client } from "@/api/client";
import { keys, useAction, useCanEdit } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { useShortcuts } from "@/lib/shortcuts";
import { Button, Drawer, Empty, ErrorState, Kbd, Skeleton } from "@/ui";
import { BulkBar } from "./bulk-bar";
import { ComposeDialog, type ComposeStart } from "./compose-dialog";
import type { ComposerHandle } from "./composer";
import { ContextPanel } from "./context-panel";
import { Conversation, messageWith } from "./conversation";
import type { Pop } from "./conversation-header";
import type { Evidence } from "./html-body";
import { LinkDialog } from "./link-dialog";
import { ThreadList } from "./list";
import { isMissing, useFilters, usePatchThreads, useThread, useThreads, type Patch, type Thread } from "./use-inbox";
import { usePanel } from "./use-panel";

export function Inbox() {
  const params = useParams();
  const id = Number(params.id) || null;
  const navigate = useNavigate();
  const [query, setQuery] = useSearchParams();
  const canEdit = useCanEdit();
  const view = useFilters();
  const { search } = view;
  const list = useThreads(view.filters);
  const thread = useThread(id);
  const patch = usePatchThreads();

  const [picked, setPicked] = useState<Set<number>>(new Set());
  const lastPicked = useRef<number | null>(null);
  const [pop, setPop] = useState<Pop>(null);
  const [linking, setLinking] = useState(false);
  const [composing, setComposing] = useState<ComposeStart | null>(null);
  const [evidence, setEvidence] = useState<(Evidence & { thread: number }) | null>(null);
  const panel = usePanel();
  const composer = useRef<ComposerHandle>(null);
  const data = thread.data;

  const go = useCallback((next: number | null) => { setPop(null); navigate(`/inbox${next ? `/${next}` : ""}${search}`); }, [navigate, search]);
  const { rows } = list;
  const place = rows.findIndex((r) => r.id === id);
  const step = (by: 1 | -1) => {
    const next = place < 0 ? rows[0] : rows[place + by];
    if (next) go(next.id);
  };

  // Opening it is reading it. A new message on an open conversation counts too.
  const read = useRef("");
  const { mutate } = patch;
  useEffect(() => {
    if (!data) return;
    const mark = `${data.id} ${data.last_message_at}`;
    if (read.current === mark) return;
    read.current = mark;
    if (data.unread && canEdit) mutate({ ids: [data.id], patch: { unread: false } });
  }, [data, canEdit, mutate]);

  const change = (ids: number[], values: Patch, said?: string, leave = false) => {
    const open = id != null && ids.includes(id);
    // Worked out before the rows move.
    const after = leave && open ? (rows.slice(place + 1).find((r) => !ids.includes(r.id)) ?? rows.slice(0, Math.max(place, 0)).filter((r) => !ids.includes(r.id)).at(-1) ?? null) : null;
    const before = [...rows, ...(data ? [data] : [])].filter((r, i, every) => ids.includes(r.id) && every.findIndex((x) => x.id === r.id) === i);
    patch.mutate({ ids, patch: values });
    if (leave && open) go(after?.id ?? null);
    if (!said) return;
    const undo = () => {
      for (const state of new Set(before.map((r) => r.state)))
        if (state !== "snoozed") patch.mutate({ ids: before.filter((r) => r.state === state).map((r) => r.id), patch: { state } });
      for (const r of before) if (r.state === "snoozed" && r.snoozed_until) patch.mutate({ ids: [r.id], patch: { snoozed_until: r.snoozed_until } });
      if (leave && open) go(id);
    };
    toast(ids.length > 1 ? `${said}: ${ids.length} conversations` : said, values.state || values.snoozed_until ? { action: { label: "Undo", onClick: undo } } : undefined);
  };
  const changeOpen = (values: Patch, said?: string, leave?: boolean) => { if (id) change([id], values, said, leave); };
  const changePicked = (values: Patch, said?: string) => { change([...picked], values, said, Boolean(values.state || values.snoozed_until)); setPicked(new Set()); };

  const pick = useCallback((target: number, range: boolean) => {
    // Read now: by the time the update below runs, lastPicked already points at this one.
    const from = range && lastPicked.current != null ? rows.findIndex((r) => r.id === lastPicked.current) : -1;
    const to = rows.findIndex((r) => r.id === target);
    lastPicked.current = target;
    setPicked((current) => {
      const next = new Set(current);
      if (from >= 0 && to >= 0) for (const r of rows.slice(Math.min(from, to), Math.max(from, to) + 1)) next.add(r.id);
      else if (!next.delete(target)) next.add(target);
      return next;
    });
  }, [rows]);

  const startQuote = useAction({
    run: (from: number) => call(client.POST("/api/v1/threads/{thread_id}/quote", { params: { path: { thread_id: from } } })),
    refresh: [keys.threads, keys.quotes],
    onDone: (quote) => navigate(`/quotes/${quote.id}`),
  });
  const reprocess = useAction({
    run: (which: number) => call(client.POST("/api/v1/threads/{thread_id}/reprocess", { params: { path: { thread_id: which } } })),
    refresh: [keys.threads],
    success: "Read again. The summary and sorting are up to date.",
  });
  const quote = () => { if (data?.quote) navigate(`/quotes/${data.quote.id}`); else if (id && canEdit && !startQuote.isPending) startQuote.mutate(id); };

  const showEvidence = (t: Thread, text: string) => {
    if (messageWith(t, text) == null) { toast("Those words are not in this conversation. They may come from an attachment."); return; }
    panel.closeDrawer();
    setEvidence((e) => ({ text, thread: t.id, n: (e?.n ?? 0) + 1 }));
  };

  const ready = Boolean(id && data && canEdit);
  const done = () => {
    if (picked.size) changePicked({ state: "done" }, "Marked done");
    else if (data && data.state !== "done") changeOpen({ state: "done" }, "Marked done", true);
  };
  useShortcuts({
    j: () => step(1),
    k: () => step(-1),
    r: () => composer.current?.reply(),
    c: () => composer.current?.note(),
    e: canEdit && (picked.size || data) ? done : undefined,
    h: ready && (data?.state === "open" || data?.state === "waiting") ? () => setPop("snooze") : undefined,
    a: ready ? () => setPop("assign") : undefined,
    q: data ? quote : undefined,
    x: id && canEdit ? () => pick(id, false) : undefined,
    Escape: picked.size ? () => setPicked(new Set()) : undefined,
  });

  // Other screens can link to a new mail: /inbox?compose=name@company.com
  const composeTo = query.get("compose");
  const starting = composing ?? (composeTo != null ? { to: composeTo ? [composeTo] : undefined } : null);
  const closeCompose = () => { setComposing(null); if (composeTo != null) setQuery((q) => { q.delete("compose"); return q; }, { replace: true }); };

  const context = data && <ContextPanel thread={data} startingQuote={startQuote.isPending} onStartQuote={quote} onLink={() => { panel.closeDrawer(); setLinking(true); }} onEvidence={(text) => showEvidence(data, text)} />;

  return (
    <div className="flex h-full overflow-hidden">
      <section aria-label="Conversations" className={cn("min-w-0 flex-1 flex-col border-r border-line bg-panel lg:flex lg:w-[340px] lg:flex-none xl:w-[320px] min-[1440px]:w-[352px]", id ? "hidden" : "flex")}>
        <ThreadList {...view} list={list} current={id} picked={picked} onPick={pick} onCompose={() => setComposing({})}
          bulk={picked.size > 0 && <BulkBar count={picked.size} all={rows.length} onAll={() => setPicked(new Set(rows.map((r) => r.id)))} onClear={() => setPicked(new Set())} onPatch={changePicked} />} />
      </section>
      <section aria-label="Conversation" className={cn("min-w-0 flex-1 lg:block", !id && "hidden")}>
        {!id ? <NoneOpen waiting={rows.length} next={() => step(1)} />
          : thread.isPending ? <Loading />
          : !data ? <ErrorState error={isMissing(thread.error) ? new Error("This conversation does not exist any more.") : thread.error!} retry={isMissing(thread.error) ? undefined : () => void thread.refetch()} />
          : <Conversation key={data.id} thread={data} evidence={evidence?.thread === data.id ? evidence : null} composer={composer} pop={pop} setPop={setPop}
              onPatch={changeOpen} onBack={() => go(null)} onPanel={panel.toggle} onReprocess={() => reprocess.mutate(data.id)} onLink={() => setLinking(true)} />}
      </section>
      {id && panel.wide && panel.shown && (
        <aside aria-label="Quote, shipment and contact" className="scroll-thin w-[292px] shrink-0 overflow-y-auto border-l border-line bg-panel min-[1440px]:w-[320px]">
          {context ?? <div className="space-y-3 p-4"><Skeleton className="h-5 w-24" /><Skeleton className="h-4 w-full" /><Skeleton className="h-4 w-2/3" /></div>}
        </aside>
      )}
      {!panel.wide && <Drawer open={panel.drawer && Boolean(data)} onOpenChange={(open) => { if (!open) panel.closeDrawer(); }} title="About this conversation"><div className="-m-5">{context}</div></Drawer>}
      <LinkDialog open={linking} onOpenChange={setLinking} onPick={(values, said) => { if (id) patch.mutate({ ids: [id], patch: values }, { onSuccess: () => toast.success(said) }); }} />
      <ComposeDialog start={starting} onClose={closeCompose} />
    </div>
  );
}

const NoneOpen = ({ waiting, next }: { waiting: number; next: () => void }) => (
  <div className="grid h-full place-items-center">
    <Empty icon={<Mail />} title={waiting ? "Pick a conversation" : "Nothing to open here"} action={waiting > 0 && <Button onClick={next}>Open the first one<Kbd>J</Kbd></Button>}>
      {waiting > 0 && "Work down the list from the top. Finish one and the next opens."}
    </Empty>
  </div>
);

const Loading = () => (
  <div role="status" aria-label="Loading conversation">
    <div className="h-[52px] border-b border-line bg-panel" />
    <div className="space-y-2.5 border-b border-line bg-panel px-4 pb-3.5 pt-3.5"><Skeleton className="h-5 w-2/3" /><Skeleton className="h-4 w-40" /></div>
    <div className="p-4"><div className="space-y-3 rounded border border-line bg-panel p-4"><Skeleton className="h-4 w-48" /><Skeleton className="h-4 w-full" /><Skeleton className="h-4 w-5/6" /><Skeleton className="h-4 w-3/5" /></div></div>
  </div>
);

