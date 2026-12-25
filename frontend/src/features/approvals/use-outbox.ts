/** Drafts and queued mail. Shared by Approvals and the inbox. */
import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { call, client, type S } from "@/api/client";
import { keys, useAction, useSendToast } from "@/api/hooks";

export type Item = S["OutboxOut"];
export type Status = Item["status"];

export const LINKED = [keys.outbox, keys.threads, keys.quotes, keys.shipments, keys.invoices, keys.agents];
const at = (id: number) => ({ params: { path: { item_id: id } } });

export const useAgents = () => useQuery({ queryKey: keys.agents, queryFn: () => call(client.GET("/api/v1/agents")), staleTime: 60_000 });

/** "intake" -> "Intake", and "user" -> your team. */
export function useAuthorName() {
  const agents = useAgents().data;
  return (author: string) => {
    if (author === "user") return "your team";
    const words = author.replace(/_/g, " ");
    return agents?.find((a) => a.key === author)?.name ?? words[0].toUpperCase() + words.slice(1);
  };
}

type Outbox = S["Page_OutboxOut_"];

export function useOutboxActions({ onDecided }: { onDecided?: (item: Item) => void } = {}) {
  const sendToast = useSendToast();
  const qc = useQueryClient();
  /** Takes it out of the lists at once so the next draft is ready; the refetch afterwards has the last word. */
  const drop = (id: number) => {
    for (const [key, page] of qc.getQueriesData<Outbox>({ queryKey: [...keys.outbox, "list"] }))
      if (page?.items.some((i) => i.id === id)) qc.setQueryData<Outbox>(key, { items: page.items.filter((i) => i.id !== id), total: page.total - 1 });
  };
  const approve = useAction({
    run: (item: Item) => { onDecided?.(item); drop(item.id); return call(client.POST("/api/v1/outbox/{item_id}/approve", at(item.id))); },
    refresh: LINKED,
    onDone: sendToast,
  });
  const dismiss = useAction({
    run: (item: Item) => { onDecided?.(item); drop(item.id); return call(client.POST("/api/v1/outbox/{item_id}/dismiss", at(item.id))); },
    refresh: LINKED,
    success: "Dismissed. It will not be sent.",
  });
  const undo = useAction({
    run: (item: Item) => call(client.POST("/api/v1/outbox/{item_id}/undo", at(item.id))),
    refresh: LINKED,
    success: "Not sent. It is a draft again.",
  });
  const save = useAction({
    run: ({ item, patch }: { item: Item; patch: S["OutboxPatch"] }) => call(client.PATCH("/api/v1/outbox/{item_id}", { ...at(item.id), body: patch })),
    refresh: LINKED,
  });
  const saveAndSend = useAction({
    run: async ({ item, patch }: { item: Item; patch: S["OutboxPatch"] }) => {
      await call(client.PATCH("/api/v1/outbox/{item_id}", { ...at(item.id), body: patch }));
      const sent = await call(client.POST("/api/v1/outbox/{item_id}/approve", at(item.id)));
      onDecided?.(item);
      return sent;
    },
    refresh: LINKED,
    onDone: sendToast,
  });
  return { approve, dismiss, undo, save, saveAndSend, busy: approve.isPending || dismiss.isPending || saveAndSend.isPending };
}

/** Seconds until something leaves; 0 once it is on its way. */
export function useCountdown(until: string | null): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!until) return;
    const timer = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(timer);
  }, [until]);
  return until ? Math.max(0, Math.ceil((new Date(until).getTime() - now) / 1000)) : 0;
}

export const notifyBulk = (result: S["BulkResult"]) => {
  const skipped = Object.values(result.skipped);
  if (skipped.length) toast.error(`${skipped.length} not sent: ${skipped[0]}`);
};
