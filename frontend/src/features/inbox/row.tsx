import { memo } from "react";
import { Link } from "react-router-dom";
import { Paperclip, ShieldAlert } from "lucide-react";
import { cn } from "@/lib/cn";
import { fmtDateTime, fmtWhen } from "@/lib/format";
import { CATEGORY } from "@/lib/labels";
import { Avatar, Checkbox, Deadline, Ref, Tag } from "@/ui";
import { fmtSnooze } from "./snooze";
import { LabelDot } from "./thread-actions";
import type { Row, View } from "./use-inbox";

interface Props { row: Row; view: View; to: string; current: boolean; picked: boolean; picking: boolean; onPick?: (id: number, range: boolean) => void }

export const ListRow = memo(function ListRow({ row, view, to, current, picked, picking, onPick }: Props) {
  const who = row.contact_name || row.contact_email || "Unknown sender";
  const company = row.customer?.name ?? row.partner?.company;
  const waitingOnUs = row.needs_reply && row.reply_due_at && row.state === "open";
  // Most mail has nothing to add, so most rows stay three lines high.
  const facts = row.warnings.length > 0 || row.priority === "urgent" || row.quote || row.shipment || row.label || row.has_files || row.assignee;
  return (
    <li className={cn("group relative select-none border-b border-line", current ? "bg-action-soft" : picked ? "bg-action-soft/60" : "hover:bg-sunken")}>
      {current && <span aria-hidden className="absolute inset-y-0 left-0 w-[3px] bg-action" />}
      {onPick && (
        // The whole gutter is the target, so a thumb can hit it.
        <span className="absolute left-0 top-0 z-10 flex h-full w-10 cursor-pointer justify-center pt-[11px]" onClick={(e) => onPick(row.id, e.shiftKey)}>
          <Checkbox checked={picked} aria-label={`Select ${who}: ${row.subject}`}
            className={cn("transition-opacity focus-visible:opacity-100 group-hover:opacity-100 [@media(pointer:coarse)]:opacity-60", !picked && !picking && "opacity-0")} />
        </span>
      )}
      <Link to={to} aria-current={current || undefined} className="block py-2.5 pl-10 pr-4 focus-visible:ring-inset focus-visible:ring-offset-0">
        {row.unread && !picked && !picking && <span aria-hidden className={cn("absolute left-4 top-4 size-2 rounded-[1px] bg-action", onPick && "group-hover:opacity-0 [@media(pointer:coarse)]:top-10")} />}
        <span className="flex items-baseline gap-2">
          <span className={cn("min-w-0 flex-1 truncate", row.unread ? "font-semibold" : "font-medium")}>
            {row.unread && <span className="sr-only">Unread. </span>}{who}
            {company && company !== who && <span className="font-normal text-muted">, {company}</span>}
          </span>
          {waitingOnUs
            ? <Deadline at={row.reply_due_at} className="text-xs" />
            : <time dateTime={row.last_message_at} title={fmtDateTime(row.last_message_at)} className="num shrink-0 text-xs text-muted">{row.snoozed_until && view === "snoozed" ? `until ${fmtSnooze(new Date(row.snoozed_until))}` : fmtWhen(row.last_message_at)}</time>}
        </span>
        <span className={cn("mt-0.5 block truncate text-sm", row.unread && "font-semibold")}>{row.subject || "(no subject)"}{row.message_count > 1 && <span className="num font-normal text-muted"> ({row.message_count})</span>}</span>
        {(row.summary || row.preview) && <span className="mt-0.5 line-clamp-1 text-sm text-muted">{row.summary || row.preview}</span>}
        {facts && <span className="mt-1.5 flex h-5 items-center gap-2 overflow-hidden text-xs text-muted">
          {row.warnings.length > 0 && <Tag tone="over" icon={<ShieldAlert />} className="h-5">Check sender</Tag>}
          {row.priority === "urgent" && <Tag tone="flag" className="h-5">Urgent</Tag>}
          <span className="shrink-0">{CATEGORY[row.category]}</span>
          {row.quote && <Ref className="text-xs text-ink">{row.quote.ref}</Ref>}
          {row.shipment && <Ref className="text-xs text-ink">{row.shipment.ref}</Ref>}
          {row.label && <span className="flex min-w-0 items-center gap-1"><LabelDot color={row.label.color} /><span className="truncate">{row.label.name}</span></span>}
          <span className="ml-auto flex shrink-0 items-center gap-1.5">
            {row.has_files && <Paperclip className="size-3.5" aria-label="Has attachments" />}
            {row.assignee && <Avatar name={row.assignee.name} size={18} />}
          </span>
        </span>}
      </Link>
    </li>
  );
});
