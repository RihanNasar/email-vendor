/** The coastline is heavier than the rest of a page, so the map loads on its own and the sea is there first. */
import { lazy, Suspense, type ComponentProps } from "react";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { daysUntil, fmtDate } from "@/lib/format";
import type { Lane } from "./route-map";

export type { Lane } from "./route-map";
const Chart = lazy(() => import("./route-map"));

export const RouteMap = (props: ComponentProps<typeof Chart>) => (
  <Suspense fallback={<div className={cn("bg-sea", props.className)} />}><Chart {...props} /></Suspense>
);

type Moving = Pick<S["ShipmentRow"], "status" | "etd" | "eta" | "milestones">;

/** Where it should be by now, from the dates. An estimate: nobody tells us the real position. Null when the dates do not say. */
export function progressOf(s: Moving, now = new Date()): number | null {
  if (["arrived", "customs", "delivered"].includes(s.status)) return 1;
  if (s.status !== "in_transit") return 0;
  const left = s.milestones.find((m) => m.code === "departed")?.done_at?.slice(0, 10) ?? s.etd;
  if (!left || !s.eta) return null;
  const total = daysUntil(s.eta, now) - daysUntil(left, now);
  return total <= 0 ? null : Math.min(0.96, Math.max(0.04, -daysUntil(left, now) / total));
}

export function shipmentLane(s: Pick<S["ShipmentRow"], "id" | "ref" | "origin" | "destination" | "mode" | "exception"> & Moving, linked = true): Lane {
  const progress = progressOf(s);
  const where = s.exception ? "on hold" : progress === 1 ? "arrived" : progress === 0 ? "not left yet" : s.eta ? `due ${fmtDate(s.eta)}` : "on the way";
  return { key: s.id, from: s.origin, to: s.destination, mode: s.mode, progress, held: Boolean(s.exception), label: `${s.ref}, ${where}`, href: linked ? `/shipments/${s.id}` : undefined };
}
