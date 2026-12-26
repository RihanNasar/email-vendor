import { useState } from "react";
import { toast } from "sonner";
import { ChevronRight, Send, UserRoundSearch } from "lucide-react";
import { call, client } from "@/api/client";
import { useAction } from "@/api/hooks";
import { showAddresses } from "@/lib/address";
import { cn } from "@/lib/cn";
import { plural } from "@/lib/format";
import { Button, Checkbox, Dialog } from "@/ui";
import { LINKED, notifyBulk, type Item } from "./use-outbox";

/** Everything that would be sent, spelled out, before any of it is. */
export function BulkReview({ items, author, onClose, onDone }: { items: Item[]; author: (key: string) => string; onClose: () => void; onDone: (sent: number) => void }) {
  // New addresses start unticked: those deserve a look of their own.
  const [on, setOn] = useState(() => new Set(items.filter((i) => !i.first_time_recipient).map((i) => i.id)));
  const [open, setOpen] = useState<number | null>(null);
  const send = useAction({
    run: () => call(client.POST("/api/v1/outbox/approve", { body: { ids: [...on] } })),
    refresh: LINKED,
    onDone: (result) => {
      notifyBulk(result);
      if (result.done.length) toast.success(`Sending ${plural(result.done.length, "email")}. You can stop them for a few seconds.`);
      onDone(result.done.length);
    },
  });
  const flip = (id: number) => setOn((set) => { const next = new Set(set); if (!next.delete(id)) next.add(id); return next; });
  return (
    <Dialog open onOpenChange={(o) => { if (!o) onClose(); }} size="lg" title="Approve several" description="These go out as written. Open a line to read the full text."
      footer={<>
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" disabled={!on.size} loading={send.isPending} icon={<Send className="size-4" />} onClick={() => send.mutate()}>Send {plural(on.size, "email")}</Button>
      </>}>
      <div className="flex min-h-9 items-center border-b border-line pb-2">
        <Checkbox checked={on.size === items.length ? true : on.size ? "indeterminate" : false} onCheckedChange={() => setOn(on.size === items.length ? new Set() : new Set(items.map((i) => i.id)))} label={<span className="text-sm font-medium">Select all {items.length}</span>} />
      </div>
      <ul className="divide-y divide-line">
        {items.map((item) => (
          <li key={item.id} className={cn("py-2.5", !on.has(item.id) && "text-muted")}>
            <div className="flex items-start gap-3">
              <Checkbox className="mt-0.5" checked={on.has(item.id)} onCheckedChange={() => flip(item.id)} aria-label={`Send: ${item.title}`} />
              <button type="button" aria-expanded={open === item.id} onClick={() => setOpen(open === item.id ? null : item.id)} className="flex min-w-0 flex-1 items-start gap-2 rounded-sm text-left">
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">{item.title}</span>
                  <span className="block break-words text-sm text-muted">{author(item.author)}, to {showAddresses([...item.to_emails, ...item.cc_emails])}</span>
                  {item.first_time_recipient && <span className="mt-0.5 flex items-center gap-1 text-sm font-medium text-flag-text"><UserRoundSearch className="size-4" aria-hidden />New address, check it first</span>}
                </span>
                <ChevronRight className={cn("mt-0.5 size-4 shrink-0 text-muted transition-transform", open === item.id && "rotate-90")} aria-hidden />
              </button>
            </div>
            {open === item.id && <div className="ml-[30px] mt-2 rounded-sm bg-sunken px-3 py-2.5 text-ink"><p className="font-semibold">{item.subject}</p><p className="mt-1.5 whitespace-pre-wrap break-words leading-relaxed">{item.body}</p></div>}
          </li>
        ))}
      </ul>
    </Dialog>
  );
}
