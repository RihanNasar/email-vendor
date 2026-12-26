import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { call, client, type S } from "@/api/client";
import { keys, useAction, useRefresh } from "@/api/hooks";
import { showAddress } from "@/lib/address";
import { plural } from "@/lib/format";

export type Quote = S["QuoteOut"];
export type Offer = S["OfferOut"];

const LIMIT = 500;
export const isClosed = (quote: Pick<Quote, "stage">) => quote.stage === "won" || quote.stage === "lost";

export const useQuotes = (q: string, customerId?: number) =>
  useQuery({
    queryKey: [...keys.quotes, "list", { q, customerId }],
    queryFn: () => call(client.GET("/api/v1/quotes", { params: { query: { q, customer_id: customerId, limit: LIMIT } } })),
    placeholderData: keepPreviousData,
    refetchInterval: 60_000,
  });

export const useQuote = (id: number) =>
  useQuery({
    queryKey: [...keys.quotes, id],
    queryFn: () => call(client.GET("/api/v1/quotes/{quote_id}", { params: { path: { quote_id: id } } })),
    // Vendors answer and customers open links while this page is on screen.
    refetchInterval: 30_000,
  });

export const useQuoteEvents = (id: number) =>
  useQuery({ queryKey: [...keys.quotes, id, "events"], queryFn: () => call(client.GET("/api/v1/quotes/{quote_id}/events", { params: { path: { quote_id: id } } })) });

export const useSuggestions = (id: number, enabled: boolean) =>
  useQuery({
    queryKey: [...keys.quotes, id, "suggestions"], enabled,
    queryFn: () => call(client.GET("/api/v1/quotes/{quote_id}/partner-suggestions", { params: { path: { quote_id: id } } })),
  });

/** Every change to a quote answers with the whole quote, so the page updates before the lists refetch. */
export function useQuoteAction<V = void>(id: number, run: (variables: V, path: { quote_id: number }) => Promise<Quote>, options: { success?: string | ((quote: Quote, variables: V) => string | undefined); onDone?: (quote: Quote, variables: V) => void } = {}) {
  const qc = useQueryClient();
  return useAction<V, Quote>({
    run: (variables) => run(variables, { quote_id: id }),
    refresh: [keys.quotes],
    success: options.success,
    onDone: (quote, variables) => {
      qc.setQueryData([...keys.quotes, id], quote);
      options.onDone?.(quote, variables);
    },
  });
}

export const usePatchQuote = (id: number) =>
  useQuoteAction<S["QuotePatch"]>(id, (body, path) => call(client.PATCH("/api/v1/quotes/{quote_id}", { params: { path }, body })));

/**
 * Asking vendors or sending a price queues one mail each but answers with the quote. This finds the mails that
 * were just queued and offers one Undo for all of them.
 */
export function useQuoteMailToast(quoteId: number) {
  const refresh = useRefresh();
  return async (kind: S["OutboxOut"]["kind"]) => {
    const page = await call(client.GET("/api/v1/outbox", { params: { query: { status: "scheduled", limit: 200 } } })).catch(() => null);
    const items = page?.items.filter((i) => i.quote?.id === quoteId && i.kind === kind && i.send_at) ?? [];
    const linked = [keys.outbox, keys.quotes, keys.threads];
    if (!items.length) {
      toast.success(kind === "quote" ? "The quote is on its way" : "The mail is on its way");
      return;
    }
    const wait = Math.max(0, Math.min(...items.map((i) => new Date(i.send_at!).getTime())) - Date.now());
    toast(items.length === 1 ? `Sending to ${showAddress(items[0].to_emails[0])}` : `Sending to ${plural(items.length, "vendor")}`, {
      duration: Math.max(wait, 2000),
      action: {
        label: "Undo",
        onClick: () => void Promise.allSettled(items.map((i) => call(client.POST("/api/v1/outbox/{item_id}/undo", { params: { path: { item_id: i.id } } })))).then((results) => {
          const failed = results.filter((r) => r.status === "rejected").length;
          if (failed) toast.error(failed === items.length ? "Too late to undo. It has already been sent." : `${failed} of ${items.length} had already been sent. The rest are drafts again, on Today.`);
          else toast("Not sent. It is a draft again, on Today.");
          refresh(...linked);
        }),
      },
    });
    window.setTimeout(() => refresh(...linked), wait + 4000);
  };
}
