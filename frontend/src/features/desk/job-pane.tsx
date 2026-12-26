import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, ArrowRight, ArrowUpRight, Check, ChevronLeft, ChevronRight } from "lucide-react";
import { useMayDecide } from "@/api/hooks";
import { DraftDetail } from "@/features/approvals/draft-detail";
import { useOutboxActions, type Item } from "@/features/approvals/use-outbox";
import { ThreadPane } from "@/features/inbox/thread-pane";
import { usePatchThreads, type Patch } from "@/features/inbox/use-inbox";
import { InvoiceDetail } from "@/features/invoices/invoice-detail";
import { BillDetail } from "@/features/receivables/bill";
import { QuotePage } from "@/features/quotes/quote";
import { RatesPage } from "@/features/rates/sheet";
import { ShipmentPage } from "@/features/shipments/shipment";
import { VendorPage } from "@/features/vendors/vendor";
import { useShortcuts } from "@/lib/shortcuts";
import { Button, buttonClass, Empty, IconButton } from "@/ui";
import { toast } from "sonner";
import type { Job, Kind } from "./queue";

const PAGE: Record<Kind, string> = { thread: "inbox", draft: "approvals?id=", invoice: "invoices", quote: "quotes", shipment: "shipments", vendor: "vendors", rates: "rates", "customer-invoice": "invoices/customers" };
const pageOf = (kind: Kind, id: number) => (kind === "draft" ? `/${PAGE.draft}${id}` : `/${PAGE[kind]}/${id}`);

interface Props {
  at: { kind: Kind; id: number };
  /** Not in the queue any more: it has been dealt with, here or by a colleague. */
  done: boolean;
  drafts: Item[];
  place: number;
  total: number;
  next: Job | null;
  onNext: () => void;
  onStep: (by: 1 | -1) => void;
  onClose: () => void;
  onOpen: (key: string) => void;
}

/** The thing itself, not a link to it: reply, approve, price or fix it here, then the next one opens. */
export function JobPane({ at, done, drafts, place, total, next, onNext, onStep, onClose, onOpen }: Props) {
  return (
    <div className="flex h-full min-w-0 flex-col">
      <div className="flex h-14 shrink-0 items-center gap-1 border-b border-line px-2 md:px-6">
        <IconButton label="Back to today" shortcut="Esc" onClick={onClose}><ArrowLeft /></IconButton>
        <span className="num flex-1 truncate px-1 text-muted">{done ? "Done" : `${place + 1} of ${total}`}</span>
        <Link to={pageOf(at.kind, at.id)} className={buttonClass("ghost", "md", "px-3 max-sm:hidden")}>Full page<ArrowUpRight className="size-4" aria-hidden /></Link>
        <IconButton label="Previous" shortcut="K" disabled={place <= 0} onClick={() => onStep(-1)}><ChevronLeft /></IconButton>
        <IconButton label="Skip to the next" shortcut="J" disabled={!next} onClick={() => onStep(1)}><ChevronRight /></IconButton>
      </div>
      {done && (
        <div role="status" className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-2 border-b border-line px-5 py-3 md:px-8">
          <p className="flex min-w-0 flex-1 basis-52 items-center gap-2.5 font-medium text-clear"><Check className="size-5 shrink-0" strokeWidth={3} aria-hidden />This one is off your list</p>
          {next ? <Button variant="primary" onClick={onNext} className="max-w-full"><span className="truncate">Next: {next.title}</span><ArrowRight className="size-4 shrink-0" aria-hidden /></Button> : <Button onClick={onClose}>Back to today</Button>}
        </div>
      )}
      <div className="min-h-0 flex-1"><Work key={`${at.kind}${at.id}`} at={at} done={done} drafts={drafts} left={total - 1} onNext={onNext} onClose={onClose} onOpen={onOpen} /></div>
    </div>
  );
}

const Scroll = ({ children }: { children: ReactNode }) => <div className="scroll-thin h-full overflow-y-auto">{children}</div>;

function Work({ at: { kind, id }, done, drafts, left, onNext, onClose, onOpen }: Pick<Props, "at" | "done" | "drafts" | "onNext" | "onClose" | "onOpen"> & { left: number }) {
  switch (kind) {
    case "thread": return <Conversation id={id} onNext={onNext} onOpen={onOpen} />;
    case "draft": {
      const item = drafts.find((d) => d.id === id);
      if (item) return <Letter item={item} left={left} onNext={onNext} onClose={onClose} />;
      return done ? <Empty icon={<Check />} title="This email is dealt with" action={<Link to={pageOf("draft", id)} className={buttonClass()}>See what happened to it</Link>} /> : null;
    }
    case "invoice": return <Scroll><InvoiceDetail id={id} back="/" /></Scroll>;
    case "customer-invoice": return <Scroll><BillDetail id={id} back="/" onGone={onNext} /></Scroll>;
    case "quote": return <Scroll><QuotePage id={id} /></Scroll>;
    case "shipment": return <Scroll><ShipmentPage id={id} /></Scroll>;
    case "rates": return <Scroll><RatesPage id={id} /></Scroll>;
    case "vendor": return <Scroll><VendorPage id={id} /></Scroll>;
  }
}

function Conversation({ id, onNext, onOpen }: { id: number; onNext: () => void; onOpen: (key: string) => void }) {
  const patch = usePatchThreads();
  const change = (values: Patch, said?: string, leave?: boolean) => {
    patch.mutate({ ids: [id], patch: values });
    const undo = () => { patch.mutate({ ids: [id], patch: { state: "open", snoozed_until: null } }); onOpen(`thread-${id}`); };
    if (said) toast(said, values.state || values.snoozed_until ? { action: { label: "Undo", onClick: undo } } : undefined);
    if (leave) onNext();
  };
  return <ThreadPane id={id} onPatch={change} />;
}

function Letter({ item, left, onNext, onClose }: { item: Item; left: number; onNext: () => void; onClose: () => void }) {
  const [editing, setEditing] = useState(false);
  const mayDecide = useMayDecide()(item);
  const actions = useOutboxActions({ onDecided: onNext });
  const waiting = mayDecide && !editing && !actions.busy;
  useShortcuts({
    y: waiting ? () => actions.approve.mutate(item) : undefined,
    e: waiting ? () => setEditing(true) : undefined,
    n: waiting ? () => actions.dismiss.mutate(item) : undefined,
  });
  return <DraftDetail item={item} actions={actions} editing={editing} onEdit={setEditing} onBack={onClose} onReuse={() => undefined} left={left} embedded />;
}

