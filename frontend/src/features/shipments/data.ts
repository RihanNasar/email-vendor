import { useQuery, useQueryClient } from "@tanstack/react-query";
import { call, client, form, type S } from "@/api/client";
import { keys, useAction } from "@/api/hooks";
import { dayGap } from "./dates";

export type View = "active" | "attention" | "delivered" | "all";
export interface ShipmentQuery { view?: View; status?: S["ShipmentBrief"]["status"]; customer_id?: number; partner_id?: number; q?: string; limit?: number }

export const useShipments = (query: ShipmentQuery, enabled = true) =>
  useQuery({
    queryKey: [...keys.shipments, "list", query],
    queryFn: () => call(client.GET("/api/v1/shipments", { params: { query } })),
    placeholderData: (previous) => previous,
    enabled,
  });

const one = (id: number) => [...keys.shipments, id];

export const useShipment = (id: number, enabled = true) =>
  useQuery({ queryKey: one(id), enabled, queryFn: () => call(client.GET("/api/v1/shipments/{shipment_id}", { params: { path: { shipment_id: id } } })) });

export const useReplacements = (id: number) =>
  useQuery({ queryKey: [...one(id), "replacements"], queryFn: () => call(client.GET("/api/v1/shipments/{shipment_id}/replacements", { params: { path: { shipment_id: id } } })) });

export const useShipmentEvents = (id: number) =>
  useQuery({ queryKey: [...one(id), "events"], queryFn: () => call(client.GET("/api/v1/shipments/{shipment_id}/events", { params: { path: { shipment_id: id } } })) });

/** Every change to a shipment answers with the whole shipment, so the page updates without waiting for a refetch. */
export function useShipmentActions(id: number) {
  const qc = useQueryClient();
  const path = { shipment_id: id };
  const store = (shipment: S["ShipmentOut"]) => qc.setQueryData(one(id), shipment);
  const refresh = [keys.shipments];

  const patch = useAction<S["ShipmentPatch"], S["ShipmentOut"]>({
    run: (body) => call(client.PATCH("/api/v1/shipments/{shipment_id}", { params: { path }, body })),
    refresh, onDone: store,
  });
  const milestone = useAction<{ id: number; patch: S["MilestonePatch"] }, S["ShipmentOut"]>({
    run: (m) => call(client.PATCH("/api/v1/shipments/{shipment_id}/milestones/{milestone_id}", { params: { path: { ...path, milestone_id: m.id } }, body: m.patch })),
    refresh, onDone: store,
  });
  const cutoff = useAction<{ code: S["CutoffOut"]["code"]; patch: S["CutoffPatch"] }, S["ShipmentOut"]>({
    run: (c) => call(client.PATCH("/api/v1/shipments/{shipment_id}/cutoffs/{code}", { params: { path: { ...path, code: c.code } }, body: c.patch })),
    refresh: [...refresh, keys.desk], onDone: store,
  });
  const slot = useAction<{ id: number; patch: S["DocumentSlotPatch"] }, S["ShipmentOut"]>({
    run: (d) => call(client.PATCH("/api/v1/shipments/{shipment_id}/documents/{slot_id}", { params: { path: { ...path, slot_id: d.id } }, body: d.patch })),
    refresh, onDone: store,
  });
  const upload = useAction<{ file: File; doc_type?: S["DocumentSlotOut"]["doc_type"] }, S["ShipmentOut"]>({
    run: (u) => call(client.POST("/api/v1/shipments/{shipment_id}/files", { params: { path }, ...form({ file: u.file, doc_type: u.doc_type }) })),
    refresh, onDone: store,
  });
  const requestDocuments = useAction<void, S["OutboxOut"]>({
    run: () => call(client.POST("/api/v1/shipments/{shipment_id}/request-documents", { params: { path } })),
    refresh: [keys.outbox],
  });
  const sendUpdate = useAction<void, S["OutboxOut"]>({
    run: () => call(client.POST("/api/v1/shipments/{shipment_id}/send-update", { params: { path } })),
    refresh: [keys.outbox],
  });
  const track = useAction<void, S["ShipmentOut"]>({
    run: () => call(client.POST("/api/v1/shipments/{shipment_id}/track", { params: { path } })),
    refresh: [...refresh, keys.desk], onDone: store,
  });
  const askVendor = useAction<void, S["OutboxOut"]>({
    run: () => call(client.POST("/api/v1/shipments/{shipment_id}/ask-vendor", { params: { path } })),
    refresh: [keys.outbox],
  });
  const askReplacements = useAction<S["ReplacementIn"], S["OutboxOut"][]>({
    run: (body) => call(client.POST("/api/v1/shipments/{shipment_id}/replacements", { params: { path }, body })),
    refresh: [keys.outbox, one(id)],
  });
  const note = useAction<string, S["EventOut"]>({
    run: (text) => call(client.POST("/api/v1/shipments/{shipment_id}/notes", { params: { path }, body: { text } })),
    refresh: [one(id)],
  });
  return { patch, milestone, cutoff, slot, upload, requestDocuments, sendUpdate, track, askVendor, askReplacements, note };
}
export type ShipmentActions = ReturnType<typeof useShipmentActions>;

/** How far the arrival has moved from the date first planned. */
export function etaDrift(s: Pick<S["ShipmentRow"], "eta" | "milestones">): { days: number; planned: string } | null {
  const step = s.milestones.find((m) => m.code === "arrived");
  const arrival = step?.done_at ?? s.eta;
  const planned = step?.done_at ? (step.planned_on ?? s.eta) : step?.planned_on;
  if (!arrival || !planned) return null;
  const days = dayGap(planned, arrival);
  return days ? { days, planned } : null;
}

/** Index of the furthest step done, -1 when nothing has happened yet. */
export const furthest = (milestones: S["MilestoneOut"][]) => milestones.reduce((max, m, i) => (m.done_at ? i : max), -1);
export const nextStep = (milestones: S["MilestoneOut"][]) => milestones[furthest(milestones) + 1];
