import { AlertTriangle, Bot, PenLine, UserRoundSearch } from "lucide-react";
import { cn } from "@/lib/cn";
import { fmtDateTime, fmtWhen } from "@/lib/format";
import { OUTBOX_KIND } from "@/lib/labels";
import { Ref } from "@/ui";
import { useAuthorName, useCountdown, type Item } from "./use-outbox";

interface Group { author: string; items: Item[] }

export function DraftList({ groups, selected, opened, onOpen, mayDecide, onReview }: { groups: Group[]; selected?: number; opened: number | null; onOpen: (id: number) => void; mayDecide: (item: Item) => boolean; onReview: (items: Item[]) => void }) {
  const author = useAuthorName();
  return groups.map((g) => {
    const mine = g.items.filter(mayDecide);
    return (
    <section key={g.author} aria-label={g.author ? `From ${author(g.author)}` : undefined}>
      {g.author && (
        <header className="sticky top-0 z-10 flex h-9 items-center gap-2 border-b border-line bg-sunken pl-4 pr-3 text-sm">
          {g.author === "user" ? <PenLine className="size-4 text-muted" aria-hidden /> : <Bot className="size-4 text-action" aria-hidden />}
          <h2 className="flex-1 font-sans text-sm font-semibold">{g.author === "user" ? "Stopped before sending" : author(g.author)} <span className="num font-normal text-muted">{g.items.length}</span></h2>
          {mine.length > 1 && <button type="button" onClick={() => onReview(mine)} className="rounded-sm font-medium text-action hover:underline">Review {mine.length} together</button>}
        </header>
      )}
      <ul>{g.items.map((item) => <DraftRow key={item.id} item={item} current={item.id === selected} opened={item.id === opened} onOpen={() => onOpen(item.id)} named={!g.author} />)}</ul>
    </section>
    );
  });
}

function DraftRow({ item, current, opened, onOpen, named }: { item: Item; current: boolean; opened: boolean; onOpen: () => void; named: boolean }) {
  const author = useAuthorName();
  const left = useCountdown(item.status === "scheduled" ? item.send_at : null);
  const when = item.sent_at ?? item.created_at;
  return (
    <li className={cn("relative border-b border-line", current ? cn("lg:bg-action-soft", opened && "bg-action-soft") : "hover:bg-sunken")}>
      {current && <span aria-hidden className="absolute inset-y-0 left-0 hidden w-[3px] bg-action lg:block" />}
      <button type="button" aria-current={current || undefined} onClick={onOpen} className="block w-full px-4 py-2.5 text-left focus-visible:ring-inset focus-visible:ring-offset-0">
        <span className="flex items-baseline gap-2">
          <span className="min-w-0 flex-1 font-medium">{item.title}</span>
          {item.status === "scheduled" ? <span className="num shrink-0 text-xs font-medium text-transit">{left ? `${left}s` : "now"}</span>
            : <time dateTime={when} title={fmtDateTime(when)} className="num shrink-0 text-xs text-muted">{fmtWhen(when)}</time>}
        </span>
        <span className="mt-0.5 block truncate text-sm text-muted">{item.to_emails.join(", ")}</span>
        <span className="mt-1 flex items-center gap-2 text-xs text-muted">
          <span>{OUTBOX_KIND[item.kind]}{named && `, ${item.author === "user" ? "by your team" : author(item.author)}`}</span>
          {item.quote && <Ref className="text-xs text-ink">{item.quote.ref}</Ref>}
          {item.shipment && <Ref className="text-xs text-ink">{item.shipment.ref}</Ref>}
          {item.first_time_recipient && item.status === "pending" && <span className="flex items-center gap-1 font-medium text-flag-text"><UserRoundSearch className="size-3.5" aria-hidden />New address</span>}
          {item.status === "failed" && <span className="flex min-w-0 items-center gap-1 text-over"><AlertTriangle className="size-3.5 shrink-0" aria-hidden /><span className="truncate">{item.error ?? "Did not send"}</span></span>}
        </span>
      </button>
    </li>
  );
}
