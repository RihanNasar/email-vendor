import { useState } from "react";
import { Check, Pencil } from "lucide-react";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { daysUntil, fmtDate, fmtDateTime, plural } from "@/lib/format";
import { Button, Field, Input, Popover } from "@/ui";
import { furthest, nextStep, type ShipmentActions } from "./data";
import { isoDay, momentOn, todayIso } from "./dates";

type Step = S["MilestoneOut"];

/** The rail from the list, big enough to work on: every step opens to mark it done, date it or reopen it. */
export function Journey({ shipment, actions, canEdit }: { shipment: S["ShipmentOut"]; actions: ShipmentActions; canEdit: boolean }) {
  const steps = shipment.milestones;
  const last = furthest(steps);
  const next = nextStep(steps);
  const held = Boolean(shipment.exception);
  const open = canEdit && shipment.status !== "cancelled";
  return (
    <section aria-label="Journey" className="rounded border border-line bg-panel">
      <ol className="flex flex-col px-4 pt-4 md:flex-row md:px-5 md:pt-6">
        {steps.map((step, i) => (
          <StepItem key={step.id} step={step} actions={actions} canEdit={open}
            state={step.done_at ? (i === last ? (held ? "held" : "current") : "done") : i < last ? "skipped" : i === last + 1 ? "next" : "ahead"}
            line={i === steps.length - 1 ? null : i < last ? "done" : "ahead"} />
        ))}
      </ol>
      {open && next && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line px-4 py-3 md:px-5">
          <p className="min-w-0 flex-1 basis-56 text-sm">
            <span className="text-muted">Next: </span><span className="font-medium">{next.label}</span>
            {next.planned_on && <PlannedNote day={next.planned_on} />}
          </p>
          <StepPopover step={next} actions={actions} align="end" trigger={<Button size="md" variant="ghost">Another date</Button>} />
          <Button variant="primary" icon={<Check className="size-4" />} loading={actions.milestone.isPending}
            onClick={() => actions.milestone.mutate({ id: next.id, patch: { done_at: new Date().toISOString() } })}>
            Mark as {next.label.toLowerCase()}
          </Button>
        </div>
      )}
    </section>
  );
}

function PlannedNote({ day }: { day: string }) {
  const days = daysUntil(day);
  return <span className={cn("num", days < 0 ? "text-over" : "text-muted")}>, planned {fmtDate(day)}{days < 0 ? ` (${plural(-days, "day")} late)` : days === 0 ? " (today)" : ""}</span>;
}

type State = "done" | "current" | "held" | "skipped" | "next" | "ahead";

function StepItem({ step, state, line, actions, canEdit }: { step: Step; state: State; line: "done" | "ahead" | null; actions: ShipmentActions; canEdit: boolean }) {
  const done = Boolean(step.done_at);
  const late = !done && state !== "skipped" && step.planned_on != null && daysUntil(step.planned_on) < 0;
  const body = (
    <>
      <span className={cn("relative z-10 grid size-6 shrink-0 place-items-center rounded-sm border-2",
        done ? "border-transit bg-transit text-panel" : state === "next" ? "border-transit bg-panel" : "border-edge/60 bg-panel",
        state === "held" && "border-over bg-over")}>
        {done && <Check className="size-4" strokeWidth={3} aria-hidden />}
      </span>
      <span className="min-w-0 flex-1 text-left">
        <span className={cn("block font-medium leading-tight", !done && state !== "next" && "text-muted")}>{step.label}</span>
        <span className={cn("num mt-0.5 block text-sm", late && state === "next" ? "text-over" : "text-muted")}>
          {done ? fmtDate(step.done_at) : state === "skipped" ? "Not recorded" : step.planned_on ? `${late ? "Was due" : "Planned"} ${fmtDate(step.planned_on)}` : "No date"}
        </span>
        {step.note && <span className="mt-0.5 line-clamp-2 block text-xs text-muted">{step.note}</span>}
      </span>
      {canEdit && <Pencil className="size-4 shrink-0 text-muted md:absolute md:right-2 md:top-0.5 md:size-3.5 md:opacity-0 md:transition-opacity md:group-hover:opacity-100 md:group-focus-visible:opacity-100" aria-hidden />}
    </>
  );
  const style = "group relative flex w-full items-start gap-3 rounded md:flex-col md:gap-2.5";
  return (
    <li className="relative min-w-0 flex-1 pb-5 md:pb-5" aria-current={state === "current" || state === "held" ? "step" : undefined}>
      {line && <span aria-hidden className={cn("absolute left-[11px] top-6 h-full w-0.5 md:left-6 md:top-[11px] md:h-0.5 md:w-full", line === "done" ? "bg-transit" : "bg-line")} />}
      {canEdit
        ? <StepPopover step={step} actions={actions} trigger={<button type="button" className={cn(style, "md:pr-3")} aria-label={`${step.label}, ${done ? `done ${fmtDate(step.done_at)}` : "not done"}. Change`}>{body}</button>} />
        : <div className={cn(style, "md:pr-3")}>{body}</div>}
    </li>
  );
}

function StepPopover({ step, actions, trigger, align }: { step: Step; actions: ShipmentActions; trigger: React.ReactNode; align?: "start" | "end" }) {
  const [open, setOpen] = useState(false);
  return (
    <Popover open={open} onOpenChange={setOpen} trigger={trigger} align={align ?? "start"} className="w-80 p-4">
      <StepForm step={step} actions={actions} onDone={() => setOpen(false)} />
    </Popover>
  );
}

function StepForm({ step, actions, onDone }: { step: Step; actions: ShipmentActions; onDone: () => void }) {
  const done = Boolean(step.done_at);
  const today = todayIso();
  const [happened, setHappened] = useState(step.done_at ? isoDay(new Date(step.done_at)) : today);
  const [planned, setPlanned] = useState(step.planned_on ?? "");
  const [note, setNote] = useState(step.note ?? "");
  const save = (patch: S["MilestonePatch"]) => {
    if (note.trim() !== (step.note ?? "")) patch.note = note.trim() || null;
    if (Object.keys(patch).length) actions.milestone.mutate({ id: step.id, patch }, { onSuccess: onDone });
    else onDone();
  };
  const redated = step.done_at ? happened !== isoDay(new Date(step.done_at)) : false;
  return (
    <div className="space-y-4">
      <p className="font-head text-lg font-semibold">{step.label}</p>
      <Field label="Happened on" hint={done ? `Marked by ${step.updated_by ?? "someone"} for ${fmtDateTime(step.done_at)}` : undefined}>
        <Input type="date" max={today} value={happened} onChange={(e) => setHappened(e.target.value)} />
      </Field>
      <Field label="Note" optional hint="Customers see this on their tracking page."><Input value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} placeholder="Vessel berthed late" /></Field>
      {done ? (
        <div className="flex justify-between gap-2">
          <Button size="sm" variant="ghost" onClick={() => save({ done_at: null })}>Not done yet</Button>
          <Button size="sm" variant="primary" loading={actions.milestone.isPending} disabled={!happened} onClick={() => save(redated ? { done_at: momentOn(happened) } : {})}>Save</Button>
        </div>
      ) : (
        <>
          <Button variant="primary" className="w-full" loading={actions.milestone.isPending} disabled={!happened} onClick={() => save({ done_at: momentOn(happened) })}>Mark as done</Button>
          <div className="flex items-end gap-2 border-t border-line pt-3">
            <Field label="Or plan it for" className="min-w-0 flex-1"><Input type="date" value={planned} onChange={(e) => setPlanned(e.target.value)} /></Field>
            <Button disabled={planned === (step.planned_on ?? "")} loading={actions.milestone.isPending} onClick={() => save({ planned_on: planned || null })}>Set</Button>
          </div>
        </>
      )}
    </div>
  );
}
