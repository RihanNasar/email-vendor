import { memo } from "react";
import { Link } from "react-router-dom";
import { MessageCircle, ShieldAlert } from "lucide-react";
import { showAddress } from "@/lib/address";
import { cn } from "@/lib/cn";
import { fmtDateTime, fmtWhen } from "@/lib/format";
import { Checkbox, Deadline } from "@/ui";
import { fmtSnooze } from "./snooze";
import type { Row, View } from "./use-inbox";

interface Props { row: Row; view: View; to: string; current: boolean; picked: boolean; picking: boolean; onPick?: (id: number, range: boolean) => void }

export const ListRow = memo(function ListRow({ row, view, to, current, picked, picking, onPick }: Props) {
  const who = row.contact_name || (row.contact_email && showAddress(row.contact_email)) || "Unknown sender";
  const company = row.customer?.name ?? row.partner?.company;
  const waitingOnUs = row.needs_reply && row.reply_due_at && row.state === "open";
  return (
    <li className={cn("group relative select-none ", current ? "bg-panel" : picked ? "bg-action-soft/60" : "hover:bg-panel/60")}>
      {onPick && (
        // The whole gutter is the target, so a thumb can hit it.
        <span className="absolute left-0 top-0 z-10 flex h-full w-10 cursor-pointer justify-center pt-[11px]" onClick={(e) => onPick(row.id, e.shiftKey)}>
          <Checkbox checked={picked} aria-label={`Select ${who}: ${row.subject}`}
            className={cn("transition-opacity focus-visible:opacity-100 group-hover:opacity-100 [@media(pointer:coarse)]:opacity-60", !picked && !picking && "opacity-0")} />
        </span>
      )}
      <Link to={to} aria-current={current || undefined} className="block py-4 pl-10 pr-5 focus-visible:ring-inset focus-visible:ring-offset-0">
        {row.unread && !picked && !picking && <span aria-hidden className={cn("absolute left-4 top-[23px] size-1.5 rounded-full bg-action", onPick && "group-hover:opacity-0 [@media(pointer:coarse)]:top-10")} />}
        <span className="flex items-baseline gap-2">
          <span className={cn("min-w-0 flex-1 truncate", row.unread && "font-semibold")}>
            {row.unread && <span className="sr-only">Unread. </span>}{company ?? who}{row.channel === "whatsapp" && <MessageCircle className="ml-1.5 inline size-3.5 align-[-2px] text-muted" aria-label="on WhatsApp" />}
          </span>
          {waitingOnUs
            ? <Deadline at={row.reply_due_at} className="text-xs" />
            : <time dateTime={row.last_message_at} title={fmtDateTime(row.last_message_at)} className="num shrink-0 text-xs text-muted">{row.snoozed_until && view === "snoozed" ? `until ${fmtSnooze(new Date(row.snoozed_until))}` : fmtWhen(row.last_message_at)}</time>}
        </span>
        <span className={cn("mt-0.5 block truncate text-sm", row.unread ? "text-ink" : "text-muted")}>{row.subject || "(no subject)"}{row.message_count > 1 && <span className="num font-normal text-muted"> ({row.message_count})</span>}</span>
        {row.warnings.length > 0 && <span className="mt-1.5 flex items-center gap-1.5 text-sm text-over"><ShieldAlert className="size-4" aria-hidden />Check who sent this</span>}
      </Link>
    </li>
  );
});
