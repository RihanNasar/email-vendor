import { useState } from "react";
import { AlertOctagon } from "lucide-react";
import type { S } from "@/api/client";
import { fmtAgo } from "@/lib/format";
import { PROBLEM_KIND } from "@/lib/labels";
import { Button, Dialog, Field, Select, Textarea } from "@/ui";
import type { ShipmentActions } from "./data";

type Shipment = S["ShipmentOut"];
type Kind = NonNullable<Shipment["exception_kind"]>;
const NOT_LEFT = ["planned", "booked"];
const OTHERS_COULD: Kind[] = ["driver", "vehicle", "missed_pickup"];

/** Somebody else can only take over what one vendor does by road, or what has not left yet. */
export const replaceable = (s: Pick<Shipment, "status" | "mode" | "exception_kind">) =>
  s.exception_kind != null && OTHERS_COULD.includes(s.exception_kind) && (s.mode === "road" || NOT_LEFT.includes(s.status));

interface BannerProps { shipment: Shipment; actions: ShipmentActions; canEdit: boolean; onEdit: () => void; onAsk: () => void; onReplace: () => void }

export function ProblemBanner({ shipment: s, actions, canEdit, onEdit, onAsk, onReplace }: BannerProps) {
  return (
    <div role="status" className="mx-5 mt-8 flex max-w-[840px] flex-wrap items-start gap-x-4 gap-y-3 rounded-md bg-over-soft px-5 py-4 md:mx-auto">
      <AlertOctagon className="mt-0.5 size-5 shrink-0 text-over" aria-hidden />
      <div className="min-w-0 flex-1 basis-60">
        <p className="break-words font-medium text-over">On hold: {s.exception}</p>
        <p className="text-sm">Reported {fmtAgo(s.exception_at)}. The customer sees that it is on hold, not why.</p>
        {canEdit && (
          <div className="-ml-3 mt-2 flex flex-wrap gap-1">
            {s.can_ask_vendor && <Button variant="ghost" size="sm" loading={actions.askVendor.isPending} onClick={onAsk}>Ask {s.partner?.company}</Button>}
            {replaceable(s) && <Button variant="ghost" size="sm" onClick={onReplace}>Find someone else</Button>}
            <Button variant="ghost" size="sm" onClick={onEdit}>Edit</Button>
          </div>
        )}
      </div>
      {canEdit && <Button size="sm" loading={actions.patch.isPending} onClick={() => actions.patch.mutate({ exception: null })}>Problem solved</Button>}
    </div>
  );
}

export function ProblemDialog({ shipment, actions, onClose }: { shipment: Shipment; actions: ShipmentActions; onClose: () => void }) {
  const [kind, setKind] = useState<Kind | "">(shipment.exception_kind ?? "");
  const [text, setText] = useState(shipment.exception ?? "");
  // Picking a kind is enough. What somebody typed is never replaced.
  const pick = (next: Kind | "") => {
    if (!text.trim() || (kind && text === PROBLEM_KIND[kind])) setText(next && next !== "other" ? PROBLEM_KIND[next] : "");
    setKind(next);
  };
  const save = () => actions.patch.mutate({ exception: text.trim(), exception_kind: kind || null }, { onSuccess: onClose });
  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }} size="sm" title={shipment.exception ? "Change the problem" : "Report a problem"}
      description="Puts the shipment at the top of everyone's list until it is solved."
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" disabled={!text.trim()} loading={actions.patch.isPending} onClick={save}>{shipment.exception ? "Save" : "Put on hold"}</Button></>}>
      <div className="space-y-4">
        <Field label="What kind of problem">
          <Select value={kind} autoFocus onChange={(e) => pick(e.target.value as Kind | "")}>
            <option value="">Choose one</option>
            {(Object.entries(PROBLEM_KIND) as [Kind, string][]).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </Select>
        </Field>
        <Field label="What is wrong" hint="For your team. The customer only sees that it is on hold.">
          <Textarea rows={3} value={text} maxLength={1000} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && text.trim()) save(); }} />
        </Field>
      </div>
    </Dialog>
  );
}
