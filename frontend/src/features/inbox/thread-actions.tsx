/** Snooze, assign and label pickers. Popovers rather than menus, because a shortcut has to be able to open them. */
import { useState, type ComponentProps, type KeyboardEvent, type ReactNode } from "react";
import { Check, Clock, Tag as TagIcon, UserRound, UserRoundX } from "lucide-react";
import { useLabels, useMe, useTeam } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { Avatar, Button, Field, IconButton, Input, Popover } from "@/ui";
import { fmtSnooze, snoozeChoices, toLocalInput } from "./snooze";
import type { Patch } from "./use-inbox";

/** Up and down move between the choices, as in a menu. */
export function Choices({ children, label }: { children: ReactNode; label: string }) {
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (!step || (e.target as HTMLElement).tagName === "INPUT") return;
    e.preventDefault();
    const all = [...e.currentTarget.querySelectorAll<HTMLElement>("button:not(:disabled)")];
    all.at((all.indexOf(document.activeElement as HTMLElement) + step) % all.length)?.focus();
  };
  return <div role="group" aria-label={label} onKeyDown={onKeyDown} className="scroll-thin max-h-[50vh] overflow-y-auto">{children}</div>;
}

export function Choice({ icon, children, note, checked, onClick }: { icon?: ReactNode; children: ReactNode; note?: ReactNode; checked?: boolean; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} aria-pressed={checked} className="flex min-h-9 w-full items-center gap-2.5 rounded-sm px-2 py-1.5 text-left hover:bg-action-soft focus-visible:bg-action-soft focus-visible:ring-0 [&_svg]:size-4 [&_svg]:shrink-0">
      {icon}
      <span className="min-w-0 flex-1 truncate">{children}</span>
      {note && <span className="num shrink-0 text-sm text-muted">{note}</span>}
      {checked && <Check className="text-action" aria-hidden />}
    </button>
  );
}

interface PickerProps { open: boolean; onOpenChange: (open: boolean) => void; onPick: (patch: Patch, said: string) => void; disabled?: boolean; text?: boolean }

type TriggerProps = Omit<ComponentProps<typeof Button>, "size"> & { text?: boolean; label: string; shortcut?: string };
/** Passes everything on, so the popover can put its own handlers and aria attributes on the button. */
const Trigger = ({ text, label, shortcut, icon, ...rest }: TriggerProps) =>
  text ? <Button size="sm" icon={icon} {...rest}>{label}</Button> : <IconButton label={label} shortcut={shortcut} {...rest}>{icon}</IconButton>;

const PickerPopover = ({ className, ...props }: ComponentProps<typeof Popover>) => <Popover className={cn("p-1.5", className)} {...props} />;

export function SnoozePicker({ open, onOpenChange, onPick, disabled, text, due }: PickerProps & { due?: string | null }) {
  return (
    <PickerPopover open={open} onOpenChange={onOpenChange} className="w-[300px]" trigger={<Trigger text={text} label="Snooze" shortcut="H" disabled={disabled} icon={<Clock className="size-4" />} />}>
      {open && <SnoozeChoices due={due} pick={(date) => { onOpenChange(false); onPick({ snoozed_until: date.toISOString() }, `Snoozed until ${fmtSnooze(date)}`); }} />}
    </PickerPopover>
  );
}

function SnoozeChoices({ due, pick }: { due?: string | null; pick: (date: Date) => void }) {
  const [now] = useState(() => new Date());
  const [custom, setCustom] = useState("");
  const deadline = due ? new Date(due) : null;
  const late = (date: Date) => deadline != null && deadline > now && date > deadline;
  const chosen = custom ? new Date(custom) : null;
  const past = chosen != null && chosen <= now;
  const choices = snoozeChoices(now);
  return (
    <>
      {deadline && choices.some((c) => late(c.at)) && <p className="mb-1 rounded-sm bg-flag-soft px-2 py-1.5 text-sm text-flag-text">Your reply is due {fmtSnooze(deadline, now)}. {choices.every((c) => late(c.at)) ? "All of these are later than that." : "Marked times are later than that."}</p>}
      <Choices label="Snooze until">
        {choices.map((c) => (
          <Choice key={c.label} onClick={() => pick(c.at)} note={<span className={cn(late(c.at) && "text-flag-text")}>{late(c.at) && <span className="sr-only">After the deadline: </span>}{fmtSnooze(c.at, now)}{late(c.at) && " *"}</span>}>{c.label}</Choice>
        ))}
      </Choices>
      <form className="mt-1.5 border-t border-line px-2 pb-1 pt-2.5" onSubmit={(e) => { e.preventDefault(); if (chosen && !past) pick(chosen); }}>
        <Field label="Pick a date and time" error={past ? "That time has already gone" : undefined}>
          <Input type="datetime-local" min={toLocalInput(now)} value={custom} onChange={(e) => setCustom(e.target.value)} />
        </Field>
        {chosen && !past && late(chosen) && <p className="mt-2 rounded-sm bg-flag-soft px-2 py-1.5 text-sm text-flag-text">Your reply is due {fmtSnooze(deadline!, now)}. This wakes up after that.</p>}
        {chosen && !past && <Button type="submit" size="sm" variant="primary" className="mt-2">Snooze until {fmtSnooze(chosen, now)}</Button>}
      </form>
    </>
  );
}

export function AssignPicker({ open, onOpenChange, onPick, disabled, text, current }: PickerProps & { current?: number }) {
  const me = useMe().data?.user;
  const team = (useTeam().data ?? []).filter((u) => u.active && u.role !== "viewer");
  const people = [...team.filter((u) => u.id === me?.id), ...team.filter((u) => u.id !== me?.id)];
  const pick = (id: number | null, said: string) => { onOpenChange(false); onPick({ assignee_id: id }, said); };
  return (
    <PickerPopover open={open} onOpenChange={onOpenChange} className="w-60" trigger={<Trigger text={text} label="Assign" shortcut="A" disabled={disabled} icon={<UserRound className="size-4" />} />}>
      <Choices label="Assign to">
        {people.map((u) => <Choice key={u.id} icon={<Avatar name={u.name} size={22} />} checked={u.id === current} onClick={() => pick(u.id, u.id === me?.id ? "Assigned to you" : `Assigned to ${u.name}`)}>{u.id === me?.id ? "Me" : u.name}</Choice>)}
        {(current != null || text) && <Choice icon={<UserRoundX className="mx-[3px] text-muted" />} onClick={() => pick(null, "Nobody is assigned now")}>Nobody</Choice>}
      </Choices>
    </PickerPopover>
  );
}

export function LabelPicker({ open, onOpenChange, onPick, current, trigger }: Omit<PickerProps, "text" | "disabled"> & { current?: number; trigger?: ReactNode }) {
  const labels = (useLabels().data ?? []).filter((l) => l.active);
  const pick = (id: number | null, said: string) => { onOpenChange(false); onPick({ label_id: id }, said); };
  return (
    <PickerPopover open={open} onOpenChange={onOpenChange} className="w-60" trigger={trigger ?? <Trigger text label="Label" icon={<TagIcon className="size-4" />} />}>
      <Choices label="Label">
        {labels.map((l) => <Choice key={l.id} icon={<LabelDot color={l.color} />} checked={l.id === current} onClick={() => pick(l.id, `Labelled ${l.name}`)}>{l.name}</Choice>)}
        {!labels.length && <p className="px-2 py-2 text-sm text-muted">No labels yet. An owner can add them in Settings.</p>}
        {current != null && <Choice onClick={() => pick(null, "Label removed")}>No label</Choice>}
      </Choices>
    </PickerPopover>
  );
}

export const LabelDot = ({ color }: { color: string }) => <span aria-hidden className="size-2.5 shrink-0 rounded-[2px]" style={{ background: color }} />;
