/** Data that more than one screen needs. Hooks for a single feature live next to that feature. */
import { useMutation, useQuery, useQueryClient, type QueryKey } from "@tanstack/react-query";
import { toast } from "sonner";
import { ApiError, call, client, type S } from "./client";
import { showAddress } from "@/lib/address";

export const keys = {
  me: ["me"] as const,
  desk: ["desk"] as const,
  threads: ["threads"] as const,
  outbox: ["outbox"] as const,
  agents: ["agents"] as const,
  quotes: ["quotes"] as const,
  shipments: ["shipments"] as const,
  invoices: ["invoices"] as const,
  receivables: ["receivables"] as const,
  partners: ["partners"] as const,
  customers: ["customers"] as const,
  rates: ["rates"] as const,
  billing: ["billing"] as const,
  labels: ["labels"] as const,
  templates: ["templates"] as const,
  team: ["team"] as const,
  reports: ["reports"] as const,
  clients: ["clients"] as const,
};

export const useMe = () =>
  useQuery({ queryKey: keys.me, queryFn: () => call(client.GET("/api/v1/me")), refetchInterval: 30_000 });

export const useCompany = () => useMe().data?.company;
/** May this person change things here? Everyone may look at everything. The server checks again. */
export const useCan = (permission: S["RoleOut"]["permissions"][number]) => useMe().data?.permissions.includes(permission) ?? false;

const MONEY_MAIL: Partial<Record<S["OutboxOut"]["kind"], S["RoleOut"]["permissions"][number]>> = {
  quote: "quotes", rate_request: "quotes", rate_reminder: "quotes", quote_followup: "quotes", outcome_notice: "quotes", invoice_dispute: "invoices", customer_invoice: "invoices", payment_reminder: "invoices",
};
/** Mail about prices or invoices needs the right for those as well. The same list as MAIL_KIND_NEEDS on the server. */
export function useMayDecide() {
  const can = useMe().data?.permissions;
  return (item?: Pick<S["OutboxOut"], "kind">) => Boolean(item && can?.includes("mail") && can.includes(MONEY_MAIL[item.kind] ?? "mail"));
}

export const useRoles = () =>
  useQuery({ queryKey: ["roles"], queryFn: () => call(client.GET("/api/v1/roles")), staleTime: Infinity });

export const useTeam = () =>
  useQuery({ queryKey: keys.team, queryFn: () => call(client.GET("/api/v1/team")), staleTime: 300_000 });

export const useLabels = () =>
  useQuery({ queryKey: keys.labels, queryFn: () => call(client.GET("/api/v1/labels")), staleTime: 300_000 });

export const useTemplates = () =>
  useQuery({ queryKey: keys.templates, queryFn: () => call(client.GET("/api/v1/templates")), staleTime: 300_000 });

export const usePartners = (query: { q?: string; kind?: S["PartnerBrief"]["kind"]; active?: boolean; limit?: number } = {}) =>
  useQuery({ queryKey: [...keys.partners, "list", query], queryFn: () => call(client.GET("/api/v1/partners", { params: { query } })) });

export const useCustomers = (query: { q?: string; limit?: number } = {}) =>
  useQuery({ queryKey: [...keys.customers, "list", query], queryFn: () => call(client.GET("/api/v1/customers", { params: { query } })) });

/** Almost any change can move something on the desk, a badge, or a linked record. */
export function useRefresh() {
  const qc = useQueryClient();
  return (...changed: QueryKey[]) => {
    for (const queryKey of [...changed, keys.desk, keys.me]) void qc.invalidateQueries({ queryKey });
  };
}

interface ActionOptions<V, R> {
  run: (variables: V) => Promise<R>;
  refresh?: QueryKey[];
  success?: string | ((result: R, variables: V) => string | undefined);
  onDone?: (result: R, variables: V) => void;
}

/** A mutation that refreshes what it touched and always tells the user when it failed. */
export function useAction<V = void, R = unknown>({ run, refresh = [], success, onDone }: ActionOptions<V, R>) {
  const refreshAll = useRefresh();
  return useMutation<R, Error, V>({
    mutationFn: run,
    onSuccess: (result, variables) => {
      const message = typeof success === "function" ? success(result, variables) : success;
      if (message) toast.success(message);
      onDone?.(result, variables);
    },
    // 402: their plan does not cover it, so show where to change that.
    onError: (error) => toast.error(error.message, error instanceof ApiError && error.status === 402 ? { duration: 9000, action: { label: "See plans", onClick: () => { window.history.pushState(null, "", "/settings/billing"); window.dispatchEvent(new PopStateEvent("popstate")); } } } : undefined),
    onSettled: () => refreshAll(...refresh),
  });
}

/** After anything is queued to send: a toast with Undo for as long as undo still works. */
export function useSendToast() {
  const refresh = useRefresh();
  const linked = [keys.outbox, keys.threads, keys.quotes, keys.shipments, keys.invoices, keys.receivables];
  return (item: S["OutboxOut"]) => {
    if (item.status !== "scheduled" || !item.send_at) return;
    const wait = Math.max(0, new Date(item.send_at).getTime() - Date.now());
    toast(`Sending to ${showAddress(item.to_emails[0])}${item.to_emails.length > 1 ? ` and ${item.to_emails.length - 1} more` : ""}`, {
      duration: Math.max(wait, 2000),
      action: {
        label: "Undo",
        onClick: () =>
          void call(client.POST("/api/v1/outbox/{item_id}/undo", { params: { path: { item_id: item.id } } }))
            .then(() => toast("Not sent. It is a draft again."))
            .catch((e: Error) => toast.error(e.message))
            .finally(() => refresh(...linked)),
      },
    });
    window.setTimeout(() => refresh(...linked), wait + 4000);
  };
}
