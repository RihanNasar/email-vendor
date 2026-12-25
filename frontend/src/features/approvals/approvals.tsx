import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { CheckCheck, CircleCheckBig, Inbox } from "lucide-react";
import { call, client } from "@/api/client";
import { keys, useCan, useMayDecide } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { plural } from "@/lib/format";
import { useShortcuts } from "@/lib/shortcuts";
import { Button, Empty, ErrorState, Skeleton } from "@/ui";
import { ComposeDialog, type ComposeStart } from "@/features/inbox/compose-dialog";
import { BulkReview } from "./bulk-review";
import { DraftDetail } from "./draft-detail";
import { DraftList } from "./draft-list";
import { TABS, useAuthorName, useOutboxActions, useOutboxTab, type Item } from "./use-outbox";

export function Approvals() {
  const [params, setParams] = useSearchParams();
  const tab = TABS.find((t) => t.value === params.get("tab")) ?? TABS[0];
  const id = Number(params.get("id")) || null;
  const canEdit = useCan("mail");
  const mayDecide = useMayDecide();
  const author = useAuthorName();
  const list = useOutboxTab(tab);
  const [editing, setEditing] = useState<number | null>(null);
  const [reviewing, setReviewing] = useState<Item[] | null>(null);
  const [composing, setComposing] = useState<ComposeStart | null>(null);

  // Waiting drafts are grouped by who wrote them: ten reminders in a row are quicker to judge than ten different things.
  const groups = useMemo(() => {
    if (tab.value !== "waiting") return list.items.length ? [{ author: "", items: list.items }] : [];
    const by = new Map<string, Item[]>();
    for (const item of list.items) by.set(item.author, [...(by.get(item.author) ?? []), item]);
    const all = [...by].map(([name, items]) => ({ author: name, items }));
    // What this person can decide comes first; the rest is for a colleague.
    return [...all.filter((g) => g.items.some(mayDecide)), ...all.filter((g) => !g.items.some(mayDecide))];
    // eslint-disable-next-line react-hooks/exhaustive-deps -- mayDecide is new on every render and only follows the role
  }, [list.items, tab.value]);
  const flat = groups.flatMap((g) => g.items);

  const go = (next: { tab?: string; id?: number | null }) =>
    setParams((current) => {
      const p = new URLSearchParams(current);
      if (next.tab) { if (next.tab === "waiting") p.delete("tab"); else p.set("tab", next.tab); p.delete("id"); }
      if (next.id !== undefined) { if (next.id) p.set("id", String(next.id)); else p.delete("id"); }
      return p;
    }, { replace: true });

  // A link can point at something that has since moved to another tab.
  const listed = flat.find((i) => i.id === id);
  const lookup = useQuery({ queryKey: [...keys.outbox, "detail", id], enabled: id != null && !listed && !list.isPending, queryFn: () => call(client.GET("/api/v1/outbox/{item_id}", { params: { path: { item_id: id! } } })) });
  const selected = id == null ? flat[0] : (listed ?? lookup.data);
  const place = flat.findIndex((i) => i.id === selected?.id);

  const actions = useOutboxActions({
    onDecided: (item) => {
      setEditing(null);
      const at = flat.findIndex((i) => i.id === item.id);
      const next = flat[at + 1] ?? flat[at - 1];
      // On a desktop the first draft shows by itself; keep the address in step only when a draft was opened by hand.
      if (id != null) go({ id: next?.id ?? null });
      else if (next && at > 0) go({ id: next.id });
    },
  });
  const step = (by: 1 | -1) => { const next = flat[place + by]; if (next) { setEditing(null); go({ id: next.id }); } };
  const waiting = mayDecide(selected) && selected?.status === "pending" && editing == null && !actions.busy;
  useShortcuts({
    j: () => step(1),
    k: () => step(-1),
    y: waiting ? () => actions.approve.mutate(selected) : undefined,
    e: waiting ? () => setEditing(selected.id) : undefined,
    n: waiting ? () => actions.dismiss.mutate(selected) : undefined,
  }, reviewing == null);

  return (
    <div className="flex h-full overflow-hidden">
      <section aria-label="Drafts" className={cn("min-w-0 flex-1 flex-col border-r border-line bg-panel lg:flex lg:w-[340px] lg:flex-none min-[1440px]:w-[380px]", id ? "hidden" : "flex")}>
        <header className="shrink-0 border-b border-line">
          <div className="flex h-[52px] items-center justify-between gap-2 pl-4 pr-3">
            <h1 className="truncate text-xl min-[390px]:text-2xl">Outgoing mail</h1>
            {canEdit && tab.value === "waiting" && flat.filter(mayDecide).length > 1 && <Button size="sm" className="h-8 shrink-0" icon={<CheckCheck className="size-4" />} onClick={() => setReviewing(flat.filter(mayDecide))}>Approve several</Button>}
          </div>
          <div role="group" aria-label="Show" className="scroll-thin flex overflow-x-auto px-2">
            {TABS.map((t) => (
              <button key={t.value} type="button" aria-pressed={t.value === tab.value} onClick={() => { setEditing(null); go({ tab: t.value }); }}
                className={cn("relative flex h-10 shrink-0 items-center gap-1.5 px-2 text-sm font-medium after:absolute after:inset-x-2 after:bottom-0 after:h-[3px] focus-visible:ring-inset focus-visible:ring-offset-0", t.value === tab.value ? "text-ink after:bg-action" : "text-muted hover:text-ink")}>
                {t.label}{t.value === tab.value && list.total > 0 && <span className="num font-normal">{list.total}</span>}
              </button>
            ))}
          </div>
        </header>
        <div className="scroll-thin min-h-0 flex-1 overflow-y-auto">
          {list.isPending ? <ListLoading />
            : list.error ? <ErrorState error={list.error} retry={list.refetch} />
            : !flat.length ? <Empty className="lg:hidden" icon={tab.value === "waiting" ? <CircleCheckBig /> : <Inbox />} title={tab.empty}>{tab.hint}</Empty>
            : <DraftList groups={groups} selected={selected?.id} opened={id} onOpen={(next) => { setEditing(null); go({ id: next }); }} mayDecide={mayDecide} onReview={setReviewing} />}
        </div>
      </section>
      <section aria-label="Draft" className={cn("min-w-0 flex-1 bg-ground lg:block", !id && "hidden")}>
        {selected ? (
          <DraftDetail key={selected.id} item={selected} actions={actions} editing={editing === selected.id} onEdit={(on) => setEditing(on ? selected.id : null)} onBack={() => go({ id: null })}
            left={selected.status === "pending" && place >= 0 ? flat.length - 1 : 0}
            onReuse={() => setComposing({ to: selected.to_emails, cc: selected.cc_emails, subject: selected.subject, body: selected.body })} />
        ) : id && lookup.isError ? <ErrorState error={lookup.error} retry={() => go({ id: null })} />
          : list.isPending || (id && lookup.isPending) ? <DetailLoading />
          : <div className="grid h-full place-items-center"><Empty icon={tab.value === "waiting" ? <CircleCheckBig /> : <Inbox />} title={tab.empty}>{tab.hint}</Empty></div>}
      </section>
      {reviewing && <BulkReview items={reviewing} author={author} onClose={() => setReviewing(null)} onDone={(sent) => { setReviewing(null); if (sent) go({ tab: "sending" }); }} />}
      <ComposeDialog start={composing} onClose={() => setComposing(null)} />
      <p className="sr-only" role="status">{!list.isPending && tab.value === "waiting" && (flat.length ? `${plural(flat.length, "draft")} waiting` : "Nothing is waiting")}</p>
    </div>
  );
}

const ListLoading = () => (
  <div role="status" aria-label="Loading drafts" className="divide-y divide-line">
    {Array.from({ length: 5 }, (_, i) => <div key={i} className="space-y-2 px-4 py-3.5"><Skeleton className="h-3.5 w-3/4" /><Skeleton className="h-3 w-1/2" /></div>)}
  </div>
);
const DetailLoading = () => (
  <div role="status" aria-label="Loading draft" className="mx-auto max-w-3xl space-y-4 p-6"><Skeleton className="h-7 w-2/3" /><Skeleton className="h-4 w-1/2" /><Skeleton className="h-64 w-full" /></div>
);
