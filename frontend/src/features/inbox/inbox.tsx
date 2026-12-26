import { useCallback, useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Mail } from "lucide-react";
import { useCan } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { useShortcuts } from "@/lib/shortcuts";
import { Button, Empty, Kbd } from "@/ui";
import { BulkBar } from "./bulk-bar";
import { ComposeDialog, type ComposeStart } from "./compose-dialog";
import { ThreadList } from "./list";
import { ThreadPane } from "./thread-pane";
import { useFilters, usePatchThreads, useThread, useThreads, type Patch } from "./use-inbox";

export function Inbox() {
  const params = useParams();
  const id = Number(params.id) || null;
  const navigate = useNavigate();
  const [query, setQuery] = useSearchParams();
  const canEdit = useCan("mail");
  const view = useFilters();
  const { search } = view;
  const list = useThreads(view.filters);
  const patch = usePatchThreads();

  const [picked, setPicked] = useState<Set<number>>(new Set());
  const lastPicked = useRef<number | null>(null);
  const [composing, setComposing] = useState<ComposeStart | null>(null);
  const data = useThread(id).data;

  const go = useCallback((next: number | null) => navigate(`/inbox${next ? `/${next}` : ""}${search}`), [navigate, search]);
  const { rows } = list;
  const place = rows.findIndex((r) => r.id === id);
  const step = (by: 1 | -1) => {
    const next = place < 0 ? rows[0] : rows[place + by];
    if (next) go(next.id);
  };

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

  useShortcuts({
    j: () => step(1),
    k: () => step(-1),
    e: canEdit && picked.size ? () => changePicked({ state: "done" }, "Marked done") : undefined,
    x: id && canEdit ? () => pick(id, false) : undefined,
    Escape: picked.size ? () => setPicked(new Set()) : undefined,
  });

  // Other screens can link to a new mail: /inbox?compose=name@company.com
  const composeTo = query.get("compose");
  const starting = composing ?? (composeTo != null ? { to: composeTo ? [composeTo] : undefined } : null);
  const closeCompose = () => { setComposing(null); if (composeTo != null) setQuery((q) => { q.delete("compose"); return q; }, { replace: true }); };

  return (
    <div className="flex h-full overflow-hidden">
      <section aria-label="Conversations" className={cn("min-w-0 flex-1 flex-col border-r border-line bg-ground lg:flex lg:w-[340px] lg:flex-none xl:w-[320px] min-[1440px]:w-[352px]", id ? "hidden" : "flex")}>
        <ThreadList {...view} list={list} current={id} picked={picked} onPick={pick} onCompose={() => setComposing({})}
          bulk={picked.size > 0 && <BulkBar count={picked.size} all={rows.length} onAll={() => setPicked(new Set(rows.map((r) => r.id)))} onClear={() => setPicked(new Set())} onPatch={changePicked} />} />
      </section>
      <section aria-label="Conversation" className={cn("min-w-0 flex-1 lg:block", !id && "hidden")}>
        {id ? <ThreadPane key={id} id={id} side onPatch={changeOpen} onBack={() => go(null)} shortcuts={!picked.size} /> : <NoneOpen waiting={rows.length} next={() => step(1)} />}
      </section>
      <ComposeDialog start={starting} onClose={closeCompose} />
    </div>
  );
}

const NoneOpen = ({ waiting, next }: { waiting: number; next: () => void }) => waiting ? (
  <div className="grid h-full place-items-center">
    <Empty icon={<Mail />} title="Pick a conversation" action={<Button onClick={next}>Open the first one<Kbd>J</Kbd></Button>}>Work down the list from the top. Finish one and the next opens.</Empty>
  </div>
) : (
  <Empty className="mx-auto max-w-2xl px-8 lg:!grid-cols-1" icon={<Mail />} title="Nothing waits for an answer"
    example={[["Najd Home", "Please quote 2 x 40HC, Shanghai to Jeddah", "A quote was started", "08:12"], ["Gulf Line", "Our rate is USD 4,475 all in", "Added to the quote", "09:40"], ["Desert Haul", "The truck broke down before the border", "Shipment put on hold", "10:05"]]}>
    New mail is sorted as it comes in, and what it asks for is already prepared when you open it.
  </Empty>
);
