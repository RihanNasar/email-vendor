import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ArrowLeft, Bot, Check, PenLine, RotateCcw, Send, ShieldAlert, Undo2, UserRoundSearch, X } from "lucide-react";
import { useCan, useMayDecide } from "@/api/hooks";
import { showAddress, showAddresses } from "@/lib/address";
import { fmtAgo, fmtDateTime } from "@/lib/format";
import { OUTBOX_KIND } from "@/lib/labels";
import { Button, FileChip, IconButton, Kbd, Ref, Route, Tag } from "@/ui";
import { splitQuoted } from "@/features/inbox/text";
import { useThread } from "@/features/inbox/use-inbox";
import { DraftEditor } from "./draft-editor";
import { useAuthorName, useCountdown, type Item, type useOutboxActions } from "./use-outbox";

interface Props { item: Item; actions: ReturnType<typeof useOutboxActions>; editing: boolean; onEdit: (on: boolean) => void; onBack: () => void; onReuse: () => void; left: number; /** Something around it already has the way back. */ embedded?: boolean }

/** The agent may be set to send by itself; these never do. */
const ALWAYS_WAITS: Partial<Record<Item["kind"], string>> = {
  quote: "Prices always wait for a person.",
  rate_request: "Rate requests always wait for a person.",
  invoice_dispute: "Money disputes always wait for a person.",
  payment_reminder: "Payment reminders always wait for a person: they may have paid already.",
};

export function DraftDetail({ item, actions, editing, onEdit, onBack, onReuse, left, embedded }: Props) {
  const author = useAuthorName();
  const byAgent = item.author !== "user";
  return (
    <div className="flex h-full flex-col">
      {!embedded && <div className="flex h-[52px] shrink-0 items-center gap-2 border-b border-line bg-ground px-2 lg:hidden">
        <IconButton label="Back to the list" onClick={onBack}><ArrowLeft /></IconButton>
        <span className="min-w-0 truncate font-medium">{byAgent ? author(item.author) : "Your team"}</span>
      </div>}
      <div className="scroll-thin min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-3xl space-y-5 p-4 md:p-6">
          <header>
            <h2 className="text-2xl">{item.title}</h2>
            <p className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-sm text-muted">
              <Tag>{OUTBOX_KIND[item.kind]}</Tag>
              <span>{byAgent ? `Written by ${author(item.author)}` : "Written by your team"} {fmtAgo(item.created_at)}{item.edited && ", then edited by a person"}</span>
            </p>
          </header>
          <Outcome item={item} />
          {item.first_time_recipient && item.status === "pending" && (
            <Notice tone="flag" icon={<UserRoundSearch />}><strong className="font-semibold">You have never written to this address before.</strong> Check it is spelled right and belongs to them.</Notice>
          )}
          {item.reason && (
            <div className="flex gap-3 rounded-md bg-panel px-4 py-3.5">
              {byAgent ? <Bot className="mt-0.5 size-4 shrink-0 text-action" aria-hidden /> : <PenLine className="mt-0.5 size-4 shrink-0 text-muted" aria-hidden />}
              <div><h3 className="font-sans text-sm font-semibold">Why</h3><p>{item.reason}</p>{ALWAYS_WAITS[item.kind] && <p className="mt-0.5 text-sm text-muted">{ALWAYS_WAITS[item.kind]}</p>}</div>
            </div>
          )}
          <Links item={item} />
          <article className="sheet" aria-label="The email">
            {editing ? (
              <div className="py-4">
                <DraftEditor item={item} busy={actions.saveAndSend.isPending || actions.save.isPending} onCancel={() => onEdit(false)}
                  onSend={(patch) => actions.saveAndSend.mutate({ item, patch }, { onSuccess: () => onEdit(false) })}
                  onSave={(patch) => actions.save.mutate({ item, patch }, { onSuccess: () => onEdit(false) })} />
              </div>
            ) : (
              <>
                <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 border-b border-line py-3">
                  <Line label="To">{showAddresses(item.to_emails)}</Line>
                  {item.cc_emails.length > 0 && <Line label="Cc">{item.cc_emails.join(", ")}</Line>}
                  {item.bcc_emails.length > 0 && <Line label="Bcc">{item.bcc_emails.join(", ")}</Line>}
                  <Line label="Subject"><span className="font-semibold">{item.subject}</span></Line>
                </dl>
                <div className="max-w-[72ch] whitespace-pre-wrap break-words py-5 text-md leading-relaxed">{item.body}</div>
                {item.files.length > 0 && <div className="flex flex-wrap gap-2 border-t border-line py-3">{item.files.map((f) => <FileChip key={f.id} file={f} />)}</div>}
              </>
            )}
          </article>
          {item.thread_id && <Answering id={item.thread_id} />}
        </div>
      </div>
      {!editing && <Actions item={item} actions={actions} onEdit={() => onEdit(true)} onReuse={onReuse} left={left} />}
    </div>
  );
}

const Line = ({ label, children }: { label: string; children: ReactNode }) => <><dt className="text-muted">{label}</dt><dd className="min-w-0 break-words">{children}</dd></>;

const NOTICE = { flag: "bg-flag-soft text-flag-text", over: "bg-over-soft text-over", clear: "bg-clear-soft text-clear", neutral: "bg-ink/[0.05] text-ink", transit: "bg-transit-soft text-transit" };
const Notice = ({ tone, icon, children }: { tone: keyof typeof NOTICE; icon: ReactNode; children: ReactNode }) => (
  <div className={`flex gap-3 rounded px-4 py-3 [&>svg]:mt-0.5 [&>svg]:size-4 [&>svg]:shrink-0 ${NOTICE[tone]}`}>{icon}<p className="min-w-0 break-words">{children}</p></div>
);

/** What became of it, once it is past the waiting stage. */
function Outcome({ item }: { item: Item }) {
  const left = useCountdown(item.status === "scheduled" ? item.send_at : null);
  if (item.status === "scheduled" || item.status === "sending") return <Notice tone="transit" icon={<Send />}><span className="num">{left ? `Sending in ${left} seconds. You can still stop it.` : "Sending now."}</span></Notice>;
  if (item.status === "sent") return <Notice tone="clear" icon={<Check />}>Sent {fmtDateTime(item.sent_at)}</Notice>;
  if (item.status === "failed") return <Notice tone="over" icon={<AlertTriangle />}>This did not send. {item.error}</Notice>;
  if (item.status === "dismissed") return <Notice tone="neutral" icon={<X />}>{item.error ? `Withdrawn: ${item.error}` : "Dismissed. It was not sent."}</Notice>;
  return null;
}

function Links({ item }: { item: Item }) {
  const row = "flex min-h-11 items-center gap-3 py-2 hover:bg-sunken focus-visible:ring-inset focus-visible:ring-offset-0";
  if (!item.quote && !item.shipment && !item.partner) return null;
  return (
    <ul className="divide-y divide-line border-y border-line" aria-label="About">
      {item.quote && <li><Link to={`/quotes/${item.quote.id}`} className={row}><span className="w-16 shrink-0 text-sm text-muted">Quote</span><Ref>{item.quote.ref}</Ref><span className="min-w-0 flex-1 truncate text-sm">{item.quote.origin || item.quote.destination ? <Route from={item.quote.origin} to={item.quote.destination} /> : item.quote.commodity}</span></Link></li>}
      {item.shipment && <li><Link to={`/shipments/${item.shipment.id}`} className={row}><span className="w-16 shrink-0 text-sm text-muted">Shipment</span><Ref>{item.shipment.ref}</Ref><span className="min-w-0 flex-1 truncate text-sm"><Route from={item.shipment.origin} to={item.shipment.destination} /></span></Link></li>}
      {item.partner && <li><Link to={`/vendors/${item.partner.id}`} className={row}><span className="w-16 shrink-0 text-sm text-muted">Vendor</span><span className="min-w-0 flex-1 truncate text-sm font-medium">{item.partner.company}</span></Link></li>}
    </ul>
  );
}

/** What they wrote, so an answer can be judged without leaving the page. */
function Answering({ id }: { id: number }) {
  const { data } = useThread(id);
  const last = data?.messages.filter((m) => m.direction === "in").at(-1);
  if (!data || !last) return null;
  return (
    <section className="border-t border-line pt-4">
      <div className="mb-2 flex items-baseline justify-between gap-3">
        <h3 className="text-lg">What they wrote</h3>
        <Link to={`/inbox/${id}`} className="shrink-0 text-sm link">Open conversation</Link>
      </div>
      {data.warnings.length > 0 && <div className="mb-3"><Notice tone="over" icon={<ShieldAlert />}>{data.warnings[0].message} Call them on a number you already have before you act.</Notice></div>}
      <p className="text-sm text-muted">{last.from_name || showAddress(last.from_email)}, {fmtAgo(last.sent_at)}</p>
      <p className="mt-1 line-clamp-[12] max-w-[72ch] whitespace-pre-wrap break-words border-l-2 border-line pl-3 leading-relaxed">{splitQuoted(last.body_text).own}</p>
    </section>
  );
}

function Actions({ item, actions, onEdit, onReuse, left }: Pick<Props, "item" | "actions" | "onReuse" | "left"> & { onEdit: () => void }) {
  const mayDecide = useMayDecide()(item);
  const canMail = useCan("mail");
  const seconds = useCountdown(item.status === "scheduled" ? item.send_at : null);
  if (canMail && !mayDecide && item.status === "pending")
    return <p className="shrink-0 border-t border-line bg-ground px-4 py-3 text-sm text-muted md:px-6">{["invoice_dispute", "customer_invoice", "payment_reminder"].includes(item.kind) ? "Someone who handles invoices decides about this one." : "Someone who handles quotes decides about this one."}</p>;
  if (!mayDecide || item.status === "sending" || item.status === "sent" || (item.status === "scheduled" && !seconds)) return null;
  const big = "h-11 md:h-10";
  return (
    <footer className="shrink-0 border-t border-line bg-ground py-3">
      <div className="mx-auto flex max-w-3xl flex-wrap items-center gap-2 px-4 md:px-6">
        {(item.status === "pending" || item.status === "failed") && (
          <>
            <Button variant="primary" className={`${big} flex-1 md:flex-none`} loading={actions.approve.isPending} disabled={actions.busy} icon={item.status === "failed" ? <RotateCcw className="hidden size-4 md:block" /> : <Send className="hidden size-4 md:block" />} onClick={() => actions.approve.mutate(item)}>
              {item.status === "failed" ? "Try again" : "Approve and send"}{item.status === "pending" && <Kbd className="hidden md:inline-flex">Y</Kbd>}
            </Button>
            <Button className={big} disabled={actions.busy} icon={<PenLine className="hidden size-4 md:block" />} onClick={onEdit}>Edit{item.status === "pending" && <Kbd className="hidden md:inline-flex">E</Kbd>}</Button>
            <Button className={big} variant="ghost" disabled={actions.busy} icon={<X className="hidden size-4 md:block" />} onClick={() => actions.dismiss.mutate(item)}>Dismiss{item.status === "pending" && <Kbd className="hidden md:inline-flex">N</Kbd>}</Button>
            {left > 0 && <span className="num ml-auto hidden text-sm text-muted md:inline">{left} more after this</span>}
          </>
        )}
        {item.status === "scheduled" && <Button className={big} loading={actions.undo.isPending} icon={<Undo2 className="size-4" />} onClick={() => actions.undo.mutate(item)}>Stop it<span className="num">({seconds}s)</span></Button>}
        {item.status === "dismissed" && <Button className={big} icon={<PenLine className="hidden size-4 md:block" />} onClick={onReuse}>Use as a new mail</Button>}
      </div>
    </footer>
  );
}
