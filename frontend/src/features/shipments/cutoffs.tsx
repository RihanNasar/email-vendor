import { useState } from "react";
import { Check } from "lucide-react";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { daysUntil, fmtDate } from "@/lib/format";
import { Button, Field, Input, Popover } from "@/ui";
import type { ShipmentActions } from "./data";
import { dueWords } from "./row-parts";

type Cutoff = S["CutoffOut"];

/** Cut-offs only matter until it has left. */
export const hasCutoffs = (s: S["ShipmentOut"]) => s.cutoffs.length > 0 && (s.status === "planned" || s.status === "booked");

export function cutoffNote(list: Cutoff[]): { text: string; tone: string; close: boolean } {
  const next = list.filter((c) => c.due_on && !c.done_at).sort((a, b) => a.due_on!.localeCompare(b.due_on!))[0];
  if (!next) return { text: list.some((c) => c.due_on) ? "All done" : "Not known yet", tone: "text-muted", close: false };
  const days = daysUntil(next.due_on!);
  return { text: `${next.label}: ${dueWords(next.due_on!).toLowerCase()}`, tone: days < 0 ? "text-over" : days <= 2 ? "text-flag-text" : "text-muted", close: days <= 2 };
}

export function Cutoffs({ shipment, actions, canEdit }: { shipment: S["ShipmentOut"]; actions: ShipmentActions; canEdit: boolean }) {
  const read = shipment.cutoffs.some((c) => c.due_on && c.source === "email" && !c.done_at);
  return (
    <>
      <ul className="divide-y divide-line">
        {shipment.cutoffs.map((c) => <Row key={c.code} cutoff={c} actions={actions} canEdit={canEdit} />)}
      </ul>
      <p className="mt-4 text-sm text-muted">Local time at the port, as the carrier wrote it.{read && " Dates in a dashed box were read from their email. Click one to check it."}</p>
    </>
  );
}

function Row({ cutoff: c, actions, canEdit }: { cutoff: Cutoff; actions: ShipmentActions; canEdit: boolean }) {
  const done = Boolean(c.done_at);
  const late = !done && c.due_on != null && daysUntil(c.due_on) < 0;
  const text = c.due_on ? `${fmtDate(c.due_on)}${c.due_time ? `, ${c.due_time}` : ""}` : "Add the date";
  const box = cn("num rounded-sm px-2 py-1 text-left", c.due_on && c.source === "email" && !done && "border border-dashed border-edge", !c.due_on && "text-muted", late && "text-over");
  return (
    <li className="flex flex-wrap items-center gap-x-5 gap-y-2 py-4 max-sm:justify-between">
      <span className={cn("min-w-0 flex-1 basis-48 max-sm:basis-full", done && "text-muted")}>{c.label}{late && <span className="block text-sm text-over">The cut-off has passed</span>}</span>
      {canEdit ? <Edit cutoff={c} actions={actions} trigger={<button type="button" className={cn(box, "hover:bg-sunken")} aria-label={`${c.label}, ${text}. Change`}>{text}</button>} /> : <span className={box}>{c.due_on ? text : "Not known"}</span>}
      {canEdit
        ? <Button size="sm" className="w-28" variant={done ? "ghost" : "secondary"} aria-pressed={done} aria-label={`${c.label}: ${done ? "done, undo" : "mark as done"}`} loading={actions.cutoff.isPending && actions.cutoff.variables?.code === c.code}
            onClick={() => actions.cutoff.mutate({ code: c.code, patch: { done: !done } })}>{done ? <><Check className="size-4" aria-hidden />Done</> : "Mark done"}</Button>
        : done && <span className="text-sm text-clear">Done</span>}
    </li>
  );
}

function Edit({ cutoff: c, actions, trigger }: { cutoff: Cutoff; actions: ShipmentActions; trigger: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  return <Popover open={open} onOpenChange={setOpen} trigger={trigger} align="end" className="w-80 p-5"><Form cutoff={c} actions={actions} onDone={() => setOpen(false)} /></Popover>;
}

function Form({ cutoff: c, actions, onDone }: { cutoff: Cutoff; actions: ShipmentActions; onDone: () => void }) {
  const [day, setDay] = useState(c.due_on ?? "");
  const [time, setTime] = useState(c.due_time ?? "");
  const unchecked = c.source === "email" && Boolean(c.due_on);
  const same = day === (c.due_on ?? "") && time === (c.due_time ?? "");
  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); actions.cutoff.mutate({ code: c.code, patch: { due_on: day || null, due_time: (day && time) || null } }, { onSuccess: onDone }); }}>
      <p className="font-head text-lg">{c.label}</p>
      {unchecked && c.evidence && <p className="text-sm text-muted">From their email: “{c.evidence}”</p>}
      <div className="grid grid-cols-[minmax(0,1fr)_132px] gap-3">
        <Field label="Cut-off"><Input type="date" value={day} onChange={(e) => setDay(e.target.value)} /></Field>
        <Field label="Time" optional><Input type="time" value={time} disabled={!day} onChange={(e) => setTime(e.target.value)} /></Field>
      </div>
      <Button type="submit" variant="primary" className="w-full" disabled={same && !unchecked} loading={actions.cutoff.isPending}>{same && unchecked ? "This is right" : "Save"}</Button>
    </form>
  );
}
