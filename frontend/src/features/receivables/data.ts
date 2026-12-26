import { useQuery, useQueryClient } from "@tanstack/react-query";
import { call, client, type S } from "@/api/client";
import { keys, useAction, useSendToast } from "@/api/hooks";

export type Bill = S["CustomerInvoiceOut"];
export type View = "draft" | "open" | "overdue" | "paid" | "all";
const path = (id: number) => ({ params: { path: { bill_id: id } } });

export const useBills = (view: View, q: string, limit: number) => {
  const query = { view, q: q || undefined, limit };
  return useQuery({ queryKey: [...keys.receivables, "list", query], queryFn: () => call(client.GET("/api/v1/customer-invoices", { params: { query } })), placeholderData: (previous) => previous });
};
export const useBill = (id: number) => useQuery({ queryKey: [...keys.receivables, id], queryFn: () => call(client.GET("/api/v1/customer-invoices/{bill_id}", path(id))) });
export const useOwed = () => useQuery({ queryKey: [...keys.receivables, "owed"], queryFn: () => call(client.GET("/api/v1/customer-invoices/owed")) });

/** Starts a draft from the price that was agreed. Asked twice for one job, it is the same draft. */
export const useMakeBill = (onDone: (bill: Bill) => void) => useAction({
  run: (body: S["CustomerInvoiceIn"]) => call(client.POST("/api/v1/customer-invoices", { body })),
  refresh: [keys.receivables, keys.shipments],
  onDone,
});

export function useBillActions(id: number) {
  const qc = useQueryClient(), sendToast = useSendToast();
  const refresh = [keys.receivables, keys.shipments, keys.outbox], keep = (bill: Bill) => { qc.setQueryData([...keys.receivables, id], bill); };
  return {
    save: useAction({ run: (body: S["CustomerInvoicePatch"]) => call(client.PATCH("/api/v1/customer-invoices/{bill_id}", { ...path(id), body })), refresh, onDone: keep }),
    send: useAction({ run: (message: string | null) => call(client.POST("/api/v1/customer-invoices/{bill_id}/send", { ...path(id), body: { message } })), refresh, onDone: sendToast }),
    remind: useAction({ run: () => call(client.POST("/api/v1/customer-invoices/{bill_id}/remind", path(id))), refresh }),
    paid: useAction({ run: (paid_on: string | null) => call(client.POST("/api/v1/customer-invoices/{bill_id}/paid", { ...path(id), body: { paid_on } })), refresh, success: "Marked as paid", onDone: keep }),
    unpaid: useAction<void, Bill>({ run: () => call(client.POST("/api/v1/customer-invoices/{bill_id}/unpaid", path(id))), refresh, onDone: keep }),
    cancel: useAction({ run: (reason: string) => call(client.POST("/api/v1/customer-invoices/{bill_id}/cancel", { ...path(id), body: { reason } })), refresh, success: "Cancelled", onDone: keep }),
    drop: useAction<void, S["Ok"]>({ run: () => call(client.DELETE("/api/v1/customer-invoices/{bill_id}", path(id))), refresh, success: "Draft thrown away" }),
  };
}
