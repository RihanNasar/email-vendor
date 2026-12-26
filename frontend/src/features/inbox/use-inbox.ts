/** Server state for the inbox: the list, one conversation, and changes that show before the server answers. */
import { useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient, type InfiniteData, type QueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ApiError, call, client, type S } from "@/api/client";
import { keys, useMe, useRefresh, useTeam, useLabels } from "@/api/hooks";
import { plural } from "@/lib/format";

export type Row = S["ThreadRow"];
export type Thread = S["ThreadOut"];
export type Patch = S["ThreadPatch"];
export type View = "needs_reply" | "open" | "waiting" | "snoozed" | "done" | "spam" | "all" | "mine" | "unassigned";

export const VIEWS: { value: View; label: string; empty: string; hint: string }[] = [
  { value: "needs_reply", label: "Needs reply", empty: "Nobody is waiting for a reply", hint: "New mail that needs an answer appears here, earliest deadline first." },
  { value: "open", label: "Open", empty: "No open conversations", hint: "Everything is waiting on someone else, snoozed or done." },
  { value: "waiting", label: "Waiting", empty: "Not waiting on anyone", hint: "After you reply, a conversation sits here until they answer." },
  { value: "mine", label: "Mine", empty: "Nothing is assigned to you", hint: "Press A on a conversation to take it." },
  { value: "unassigned", label: "Unassigned", empty: "Everything has an owner", hint: "Conversations nobody has taken appear here." },
  { value: "snoozed", label: "Snoozed", empty: "Nothing is snoozed", hint: "Snoozed conversations come back at the time you pick, or as soon as they reply." },
  { value: "done", label: "Done", empty: "Nothing is marked done yet", hint: "A new reply brings a done conversation back to Open." },
  { value: "spam", label: "Spam", empty: "No spam", hint: "Mail you report as spam goes here." },
  { value: "all", label: "All mail", empty: "No mail yet", hint: "Every conversation, whatever its state." },
];

const PAGE = 50;
const listKey = [...keys.threads, "list"] as const;
export const threadKey = (id: number) => [...keys.threads, "detail", id] as const;

export interface Filters { view: View; category?: Row["category"]; label_id?: number; customer_id?: number; partner_id?: number; q: string }

/** Filters live in the address, so a view can be bookmarked and survives opening a conversation. */
export function useFilters() {
  const [params, setParams] = useSearchParams();
  const search = params.toString();
  const filters = useMemo<Filters>(() => {
    const p = new URLSearchParams(search);
    const num = (key: string) => Number(p.get(key)) || undefined;
    const view = p.get("view") as View | null;
    return {
      view: VIEWS.some((v) => v.value === view) ? view! : "needs_reply",
      category: (p.get("category") as Row["category"] | null) ?? undefined,
      label_id: num("label"), customer_id: num("customer"), partner_id: num("vendor"), q: p.get("q") ?? "",
    };
  }, [search]);
  const set = (patch: Record<string, string | number | undefined>) =>
    setParams((current) => {
      const next = new URLSearchParams(current);
      for (const [key, value] of Object.entries(patch)) if (value) next.set(key, String(value)); else next.delete(key);
      return next;
    }, { replace: true });
  return { filters, set, search: search ? `?${search}` : "" };
}

export function useThreads(filters: Filters) {
  const query = useInfiniteQuery({
    queryKey: [...listKey, filters],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => call(client.GET("/api/v1/threads", { params: { query: { ...filters, limit: PAGE, offset: pageParam } } })),
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((n, p) => n + p.items.length, 0);
      return last.items.length && loaded < last.total ? loaded : undefined;
    },
    refetchInterval: 30_000,
  });
  // A new mail can push a row from one page onto the next between two requests.
  const rows = useMemo(() => {
    const seen = new Set<number>();
    return (query.data?.pages ?? []).flatMap((p) => p.items).filter((r) => !seen.has(r.id) && seen.add(r.id));
  }, [query.data]);
  return { ...query, rows, total: query.data?.pages.at(-1)?.total ?? 0 };
}

export const useCounts = () =>
  useQuery({ queryKey: [...keys.threads, "counts"], queryFn: () => call(client.GET("/api/v1/threads/counts")), refetchInterval: 30_000 }).data;

const sending = (thread?: Thread) => thread?.outbox.some((o) => o.status === "scheduled" || o.status === "sending");

export const useThread = (id: number | null) =>
  useQuery({
    queryKey: threadKey(id ?? 0),
    enabled: id != null,
    queryFn: () => call(client.GET("/api/v1/threads/{thread_id}", { params: { path: { thread_id: id! } } })),
    refetchInterval: (query) => (sending(query.state.data) ? 5_000 : 30_000),
  });

/** Would this conversation still be in that view? Unknown means leave it where it is. */
function staysIn(view: View, row: Row, me?: number): boolean {
  switch (view) {
    case "needs_reply": return row.state === "open" && row.needs_reply;
    case "open": return row.state === "open";
    case "mine": return row.assignee?.id === me && row.state !== "done" && row.state !== "spam";
    case "unassigned": return !row.assignee && row.state !== "done" && row.state !== "spam";
    case "all": return true;
    default: return row.state === view;
  }
}

type List = InfiniteData<S["Page_ThreadRow_"], number>;

/** Applies a change to every cached copy and returns what puts it all back. */
function applyPatch(qc: QueryClient, ids: number[], patch: Patch, people: S["UserOut"][], labels: S["LabelOut"][], me?: number) {
  const before = [...qc.getQueriesData<List>({ queryKey: listKey }), ...ids.map((id) => [threadKey(id), qc.getQueryData<Thread>(threadKey(id))] as const)];
  const change = <T extends Row>(row: T): T => {
    const next = { ...row };
    if (patch.state) next.state = patch.state;
    if (patch.snoozed_until !== undefined) { next.snoozed_until = patch.snoozed_until; if (patch.snoozed_until) next.state = "snoozed"; }
    if (next.state !== "snoozed") next.snoozed_until = null;
    if (patch.unread != null) next.unread = patch.unread;
    if (patch.category) next.category = patch.category;
    if (patch.priority) next.priority = patch.priority;
    if (patch.assignee_id !== undefined) { const p = people.find((u) => u.id === patch.assignee_id); next.assignee = p ? { id: p.id, name: p.name } : null; }
    if (patch.label_id !== undefined) next.label = labels.find((l) => l.id === patch.label_id) ?? null;
    return next;
  };
  const moves = patch.state !== undefined || patch.snoozed_until !== undefined || patch.assignee_id !== undefined;
  for (const [key] of qc.getQueriesData<List>({ queryKey: listKey })) {
    const filters = key[2] as Filters;
    qc.setQueryData<List>(key, (data) => data && {
      ...data,
      pages: data.pages.map((page) => {
        const items = page.items.map((r) => (ids.includes(r.id) ? change(r) : r)).filter((r) => !moves || !ids.includes(r.id) || staysIn(filters.view, r, me));
        return { items, total: page.total - (page.items.length - items.length) };
      }),
    });
  }
  for (const id of ids) qc.setQueryData<Thread>(threadKey(id), (t) => t && change(t));
  return () => { for (const [key, data] of before) qc.setQueryData(key, data); };
}

export function usePatchThreads() {
  const qc = useQueryClient();
  const refresh = useRefresh();
  const me = useMe().data?.user.id;
  const people = useTeam().data ?? [];
  const labels = useLabels().data ?? [];
  return useMutation<S["BulkResult"] | Thread, Error, { ids: number[]; patch: Patch }, () => void>({
    mutationKey: ["patch-threads"],
    mutationFn: ({ ids, patch }) =>
      ids.length === 1
        ? call(client.PATCH("/api/v1/threads/{thread_id}", { params: { path: { thread_id: ids[0] } }, body: patch }))
        : call(client.POST("/api/v1/threads/bulk", { body: { ids, patch } })),
    onMutate: async ({ ids, patch }) => {
      await qc.cancelQueries({ queryKey: keys.threads });
      return applyPatch(qc, ids, patch, people, labels, me);
    },
    onSuccess: (result) => {
      if (!("skipped" in result)) return;
      const skipped = Object.values(result.skipped);
      if (skipped.length) toast.error(`${plural(skipped.length, "conversation")} not changed: ${skipped[0]}`);
    },
    onError: (error, _variables, rollback) => {
      rollback?.();
      toast.error(error.message);
    },
    onSettled: () => {
      // The last change in a quick series refetches; earlier ones would bring back rows that are on their way out.
      if (qc.isMutating({ mutationKey: ["patch-threads"] }) === 1) refresh(keys.threads);
    },
  });
}

export const isMissing = (error: Error | null) => error instanceof ApiError && error.status === 404;
