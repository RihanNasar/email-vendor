import { ArrowLeft, Ban, Check, ChevronDown, CornerUpLeft, Link2, MailOpen, MoreVertical, PanelRight, RotateCcw, ScanSearch, Tag as TagIcon } from "lucide-react";
import { useCan } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { CATEGORY } from "@/lib/labels";
import { Avatar, Button, Deadline, IconButton, Kbd, Menu, MenuItem, MenuLabel, MenuSeparator, Tag } from "@/ui";
import { fmtSnooze } from "./snooze";
import { AssignPicker, LabelDot, LabelPicker, SnoozePicker } from "./thread-actions";
import type { Patch, Row, Thread } from "./use-inbox";

export type Pop = "snooze" | "assign" | "label" | null;

export interface HeaderProps {
  thread: Thread;
  pop: Pop;
  setPop: (pop: Pop) => void;
  /** `leave` moves on to the next conversation. */
  onPatch: (patch: Patch, said?: string, leave?: boolean) => void;
  /** Left out when something around it already has the way back. */
  onBack?: () => void;
  onPanel: () => void;
  onReprocess: () => void;
  onLink: () => void;
}

const PRIORITY: Record<Row["priority"], string> = { urgent: "Urgent", normal: "Normal", low: "Low" };
const STATE: Partial<Record<Row["state"], string>> = { waiting: "Waiting for them", done: "Done", spam: "Spam" };
const chip = "inline-flex h-7 max-w-full items-center gap-1.5 rounded-sm px-1.5 text-sm text-muted hover:bg-ink/[0.07] hover:text-ink [&_svg]:size-3.5 [&_svg]:shrink-0";

export function ConversationHeader({ thread, pop, setPop, onPatch, onBack, onPanel, onReprocess, onLink }: HeaderProps) {
  const canEdit = useCan("mail");
  const closed = thread.state === "done" || thread.state === "spam";
  const popProps = (name: Pop) => ({ open: pop === name, onOpenChange: (open: boolean) => setPop(open ? name : null) });
  return (
    <header className="shrink-0 bg-ground">
      <div className="flex h-14 items-center gap-1 px-2 lg:px-4">
        {onBack && <IconButton label="Back to the list" className="lg:hidden" onClick={onBack}><ArrowLeft /></IconButton>}
        {canEdit && (
          <>
            {closed
              ? <Button icon={<RotateCcw className="size-4" />} onClick={() => onPatch({ state: "open" }, "Back in Open")}>Reopen</Button>
              : <Button icon={<Check className="size-4" />} onClick={() => onPatch({ state: "done" }, "Marked done", true)}>Done<Kbd className="hidden lg:inline-flex">E</Kbd></Button>}
            {thread.state === "snoozed"
              ? <Button variant="ghost" onClick={() => onPatch({ state: "open", snoozed_until: null }, "Back in Open")}>Wake now</Button>
              : !closed && <SnoozePicker {...popProps("snooze")} due={thread.reply_due_at} onPick={(patch, said) => onPatch(patch, said, true)} />}
            <AssignPicker {...popProps("assign")} current={thread.assignee?.id} onPick={(patch, said) => onPatch(patch, said)} />
          </>
        )}
        <span className="flex-1" />
        <IconButton label="Quote, shipment and contact" onClick={onPanel}><PanelRight /></IconButton>
        {canEdit && (
          <Menu trigger={<IconButton label="More actions"><MoreVertical /></IconButton>}>
            <MenuItem icon={<MailOpen />} onSelect={() => onPatch({ unread: true }, "Marked unread", true)}>Mark unread</MenuItem>
            {!thread.label && <MenuItem icon={<TagIcon />} onSelect={() => window.setTimeout(() => setPop("label"), 0)}>Add a label</MenuItem>}
            <MenuItem icon={<Link2 />} onSelect={onLink}>Link a quote or shipment</MenuItem>
            <MenuItem icon={<ScanSearch />} onSelect={onReprocess}>Read it again with AI</MenuItem>
            <MenuSeparator />
            <MenuLabel>Priority</MenuLabel>
            {(["urgent", "normal", "low"] as const).map((p) => <MenuItem key={p} checked={thread.priority === p} onSelect={() => onPatch({ priority: p })}>{PRIORITY[p]}</MenuItem>)}
            <MenuSeparator />
            {thread.state === "spam"
              ? <MenuItem icon={<CornerUpLeft />} onSelect={() => onPatch({ state: "open" }, "Moved back to Open")}>This is not spam</MenuItem>
              : <MenuItem danger icon={<Ban />} onSelect={() => onPatch({ state: "spam" }, "Moved to Spam", true)}>Report spam</MenuItem>}
          </Menu>
        )}
      </div>
      <div className="mx-auto max-w-[860px] px-5 pb-4 pt-5 md:px-8 md:pt-8">
        <h2 className="line-clamp-2 break-words text-2xl" title={thread.subject}>{thread.subject || "(no subject)"}</h2>
        <div className="-ml-1.5 mt-1 flex flex-wrap items-center gap-x-1.5 gap-y-0.5">
          {thread.state === "open" && thread.needs_reply && thread.reply_due_at && <span className="flex items-center gap-1.5 px-1.5 text-sm">Reply due <Deadline at={thread.reply_due_at} /></span>}
          {thread.state === "snoozed" && thread.snoozed_until && <Tag className="ml-1.5">Snoozed until {fmtSnooze(new Date(thread.snoozed_until))}</Tag>}
          {STATE[thread.state] && <Tag className="ml-1.5" tone={thread.state === "done" ? "clear" : "neutral"}>{STATE[thread.state]}</Tag>}
          {thread.priority !== "normal" && <Tag className="ml-1.5" tone={thread.priority === "urgent" ? "flag" : "neutral"}>{thread.priority === "urgent" ? "Urgent" : "Low priority"}</Tag>}
          {canEdit ? (
            <Menu align="start" trigger={<button type="button" className={chip} aria-label={`About: ${CATEGORY[thread.category]}. Change`}>{CATEGORY[thread.category]}<ChevronDown aria-hidden /></button>}>
              {(Object.keys(CATEGORY) as Row["category"][]).filter((c) => c !== "spam").map((c) => <MenuItem key={c} checked={thread.category === c} onSelect={() => onPatch({ category: c })}>{CATEGORY[c]}</MenuItem>)}
            </Menu>
          ) : <span className="px-1.5 text-sm text-muted">{CATEGORY[thread.category]}</span>}
          {canEdit && !thread.label && pop !== "label" ? null : canEdit ? (
            <LabelPicker {...popProps("label")} current={thread.label?.id} onPick={(patch) => onPatch(patch)} trigger={
              <button type="button" className={chip} aria-label={thread.label ? `Label: ${thread.label.name}. Change` : "Add a label"}>
                {thread.label ? <><LabelDot color={thread.label.color} /><span className="truncate">{thread.label.name}</span></> : <><TagIcon aria-hidden />Label</>}
              </button>} />
          ) : thread.label && <span className={cn(chip, "pointer-events-none")}><LabelDot color={thread.label.color} />{thread.label.name}</span>}
          {thread.assignee && <span className="flex items-center gap-1.5 px-1.5 text-sm text-muted"><Avatar name={thread.assignee.name} size={18} />{thread.assignee.name}</span>}
        </div>
      </div>
    </header>
  );
}
