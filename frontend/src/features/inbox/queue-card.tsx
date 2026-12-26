/** Mail that belongs to a conversation but has not left yet: drafts waiting for a person, and mail on its way. */
import { useState } from "react";
import { AlertTriangle, Bot, PenLine, Send, Undo2, X } from "lucide-react";
import { useCan } from "@/api/hooks";
import { showAddresses } from "@/lib/address";
import { cn } from "@/lib/cn";
import { OUTBOX_KIND } from "@/lib/labels";
import { Button, FileChip } from "@/ui";
import { DraftEditor } from "@/features/approvals/draft-editor";
import { useAuthorName, useCountdown, useOutboxActions, type Item } from "@/features/approvals/use-outbox";

export function QueueCard({ item }: { item: Item }) {
  if (item.status === "scheduled" || item.status === "sending") return <OnItsWay item={item} />;
  if (item.status === "pending" || item.status === "failed") return <Draft item={item} />;
  return null;
}

function OnItsWay({ item }: { item: Item }) {
  const canEdit = useCan("mail");
  const { undo } = useOutboxActions();
  const left = useCountdown(item.status === "scheduled" ? item.send_at : null);
  return (
    <section aria-label="Mail on its way" className="overflow-hidden rounded-md bg-sunken">
      <div className="flex min-h-11 items-center gap-3 border-b border-line px-4 py-1.5">
        <Send className="size-4 shrink-0 text-transit" aria-hidden />
        <p className="num min-w-0 flex-1 text-sm">
          <span className="font-medium">{left > 0 ? `Sending in ${left}s` : "Sending now"}</span> <span className="text-muted">to {showAddresses(item.to_emails)}</span>
        </p>
        {canEdit && left > 0 && <Button size="sm" loading={undo.isPending} icon={<Undo2 className="size-4" />} onClick={() => undo.mutate(item)}>Undo</Button>}
      </div>
      <p className="max-w-[72ch] whitespace-pre-wrap break-words px-4 py-3 leading-relaxed text-muted">{item.body}</p>
    </section>
  );
}

function Draft({ item }: { item: Item }) {
  const canEdit = useCan("mail");
  const author = useAuthorName();
  const [editing, setEditing] = useState(false);
  const { approve, dismiss, save, saveAndSend, busy } = useOutboxActions();
  const failed = item.status === "failed";
  const mine = item.author === "user";
  return (
    <section aria-label={mine ? "Unsent draft" : `Draft by ${author(item.author)}`} className={cn("rounded-md border-2 bg-panel", failed ? "border-over" : "border-ink")}>
      <header className="flex flex-wrap items-start gap-x-3 gap-y-1 px-4 pt-3">
        {failed ? <AlertTriangle className="mt-0.5 size-4 shrink-0 text-over" aria-hidden /> : mine ? <PenLine className="mt-0.5 size-4 shrink-0 text-muted" aria-hidden /> : <Bot className="mt-0.5 size-4 shrink-0 text-action" aria-hidden />}
        <div className="min-w-0 flex-1 text-sm">
          <p className="font-semibold">{failed ? "This did not send" : mine ? "Your draft, not sent" : `Draft by ${author(item.author)}`}<span className="font-normal text-muted">, {OUTBOX_KIND[item.kind].toLowerCase()}</span></p>
          {(failed ? item.error : item.reason) && <p className={failed ? "text-over" : "text-muted"}>{failed ? item.error : item.reason}</p>}
          {!editing && <p className="mt-1 break-words text-muted">to {showAddresses(item.to_emails)}{item.cc_emails.length > 0 && `, cc ${item.cc_emails.join(", ")}`}</p>}
        </div>
      </header>
      <div className="px-4 pb-4 pt-3">
        {editing ? (
          <DraftEditor item={item} busy={saveAndSend.isPending || save.isPending} onCancel={() => setEditing(false)}
            onSend={(patch) => saveAndSend.mutate({ item, patch }, { onSuccess: () => setEditing(false) })}
            onSave={(patch) => save.mutate({ item, patch }, { onSuccess: () => setEditing(false) })} />
        ) : (
          <>
            <p className="max-w-[72ch] whitespace-pre-wrap break-words leading-relaxed">{item.body}</p>
            {item.files.length > 0 && <div className="mt-3 flex flex-wrap gap-2">{item.files.map((f) => <FileChip key={f.id} file={f} />)}</div>}
            {canEdit && (
              <div className="mt-4 flex flex-wrap gap-2">
                <Button variant="primary" loading={approve.isPending} disabled={busy} icon={<Send className="size-4" />} onClick={() => approve.mutate(item)}>{failed ? "Try again" : mine ? "Send" : "Approve and send"}</Button>
                <Button disabled={busy} icon={<PenLine className="size-4" />} onClick={() => setEditing(true)}>Edit</Button>
                <Button variant="ghost" disabled={busy} icon={<X className="size-4" />} onClick={() => dismiss.mutate(item)}>Dismiss</Button>
              </div>
            )}
          </>
        )}
      </div>
    </section>
  );
}
