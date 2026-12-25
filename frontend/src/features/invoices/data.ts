import { useQuery, useQueryClient } from "@tanstack/react-query";
import { call, client, type S } from "@/api/client";
import { keys, useAction, useCompany } from "@/api/hooks";

export type Filter = "check" | "flagged" | "disputed" | "approved" | "paid" | "all";
const QUERY: Record<Filter, { status?: S["InvoiceRow"]["status"]; flagged?: boolean }> = {
  check: { status: "received" }, flagged: { flagged: true }, disputed: { status: "disputed" }, approved: { status: "approved" }, paid: { status: "paid" }, all: {},
};

export const useInvoices = (filter: Filter, q: string, limit: number) => {
  const query = { ...QUERY[filter], q: q || undefined, limit };
  return useQuery({
    queryKey: [...keys.invoices, "list", query],
    queryFn: () => call(client.GET("/api/v1/invoices", { params: { query } })),
    placeholderData: (previous) => previous,
  });
};

export const useInvoice = (id: number) =>
  useQuery({ queryKey: [...keys.invoices, id], queryFn: () => call(client.GET("/api/v1/invoices/{invoice_id}", { params: { path: { invoice_id: id } } })) });

export function useInvoiceActions(id: number) {
  const qc = useQueryClient();
  const path = { invoice_id: id };
  const refresh = [keys.invoices, keys.shipments];
  const patch = useAction<S["InvoicePatch"], S["InvoiceOut"]>({
    run: (body) => call(client.PATCH("/api/v1/invoices/{invoice_id}", { params: { path }, body })),
    refresh, onDone: (invoice) => qc.setQueryData([...keys.invoices, id], invoice),
  });
  const dispute = useAction<void, S["OutboxOut"]>({
    run: () => call(client.POST("/api/v1/invoices/{invoice_id}/dispute", { params: { path } })),
    refresh: [...refresh, keys.outbox],
  });
  return { patch, dispute };
}

export interface Overcharges { total: number; count: number; currency: string; unknown: number; vendors: { id: number; name: string; amount: number; count: number }[] }

/** Everything billed over the agreed rates, in the workspace currency. Amounts without a rate are counted, not guessed. */
export function useOvercharges(): { data?: Overcharges; flagged?: number } {
  const company = useCompany();
  const list = useInvoices("flagged", "", 500).data;
  if (!company || !list) return {};
  const vendors = new Map<number, Overcharges["vendors"][number]>();
  let total = 0, count = 0, unknown = 0;
  for (const invoice of list.items) {
    if (!invoice.overcharge || invoice.overcharge <= 0) continue;
    const rate = invoice.currency === company.base_currency ? 1 : company.exchange_rates[invoice.currency];
    if (!rate) { unknown++; continue; }
    const amount = invoice.overcharge * rate;
    total += amount;
    count++;
    const vendor = vendors.get(invoice.partner.id) ?? { id: invoice.partner.id, name: invoice.partner.company, amount: 0, count: 0 };
    vendor.amount += amount;
    vendor.count++;
    vendors.set(vendor.id, vendor);
  }
  return { flagged: list.total, data: { total, count, unknown, currency: company.base_currency, vendors: [...vendors.values()].sort((a, b) => b.amount - a.amount) } };
}
