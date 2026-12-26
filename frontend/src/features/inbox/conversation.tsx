import { useLayoutEffect, useMemo, useRef, useState, type Ref as RefProp } from "react";
import { Bot, ChevronsUpDown, ShieldAlert, StickyNote } from "lucide-react";
import type { S } from "@/api/client";
import { useCan } from "@/api/hooks";
import { fmtAgo, plural } from "@/lib/format";
import { Tooltip } from "@/ui";
import { Composer, type ComposerHandle } from "./composer";
import { ConversationHeader, type HeaderProps } from "./conversation-header";
import type { Evidence } from "./html-body";
import { htmlText } from "./html-mail";
import { ChatMessage } from "./chat-message";
import { Message } from "./message";
import { QueueCard } from "./queue-card";
import { findEvidence } from "./text";
import type { Thread } from "./use-inbox";

type Entry = { at: string; message: S["MessageOut"] } | { at: string; note: S["EventOut"] };

/** The message a value was read from: incoming ones first, because that is where facts come from. */
export function messageWith(thread: Thread, evidence: string): number | null {
  const order = [...thread.messages].sort((a, b) => Number(b.direction === "in") - Number(a.direction === "in"));
  return order.find((m) => findEvidence(m.body_text, evidence) || (m.body_html && findEvidence(htmlText(m.body_html), evidence)))?.id ?? null;
}

/** Key by thread id: which messages are unfolded and where it is scrolled belong to one conversation. */
export function Conversation({ thread, evidence, composer, ...header }: HeaderProps & { evidence: Evidence | null; composer: RefProp<ComposerHandle> }) {
  const canEdit = useCan("mail");
  const pane = useRef<HTMLDivElement>(null);
  const newest = useRef<HTMLDivElement>(null);
  const [all, setAll] = useState(false);

  const entries = useMemo<Entry[]>(() => [
    ...thread.messages.map((message) => ({ at: message.sent_at, message })),
    ...thread.events.filter((e) => e.verb === "note").map((note) => ({ at: note.created_at, note })),
  ].sort((a, b) => a.at.localeCompare(b.at)), [thread.messages, thread.events]);

  const lastId = thread.messages.at(-1)?.id;
  const lastInId = thread.messages.filter((m) => m.direction === "in").at(-1)?.id;
  const evidenceIn = useMemo(() => (evidence ? messageWith(thread, evidence.text) : null), [thread, evidence]);

  // Long conversations: the first message, a fold, then the newest ones.
  const fold = !all && entries.length > 6 ? { from: 1, to: entries.length - 3 } : null;
  const hidden = (entry: Entry, i: number) => fold != null && i >= fold.from && i < fold.to && !("message" in entry && entry.message.id === evidenceIn);

  const warned = thread.warnings.length > 0;
  // Start at the top of the newest message, so it is read from its first line. Short conversations stay at the very top,
  // and so does one with a fraud warning: that has to be seen first.
  useLayoutEffect(() => {
    if (warned) return;
    const box = pane.current;
    const top = newest.current?.offsetTop ?? 0;
    if (box && top > box.clientHeight / 2) box.scrollTop = top - 12;
  }, [warned]);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <ConversationHeader thread={thread} {...header} />
      <div ref={pane} data-conversation className="scroll-thin relative min-h-0 flex-1 overflow-y-auto" tabIndex={-1}>
        {thread.warnings.length > 0 && (
          <section aria-label="Fraud warning" className="mx-4 mb-2 mt-1 flex max-w-[812px] gap-3 rounded-md bg-over-soft px-5 py-4 min-[1240px]:mx-auto md:mx-6">
            <ShieldAlert className="mt-0.5 size-5 shrink-0 text-over" aria-hidden />
            <div className="min-w-0">
              <h3 className="text-lg text-over">This may not be who it says it is</h3>
              <ul className="mt-0.5 space-y-0.5">{thread.warnings.map((w) => <li key={w.kind + w.message}>{w.message}</li>)}</ul>
              <p className="mt-1.5 font-semibold">Call them on a number you already have before you act.</p>
            </div>
          </section>
        )}
        <div className="mx-auto max-w-[860px] space-y-3 p-4 md:px-6 md:py-5">
          {thread.summary && (
            <p className="flex gap-2.5 px-1 py-2 text-muted">
              <Bot className="mt-px size-4 shrink-0" aria-hidden />
              <span className="min-w-0"><span className="sr-only">AI summary: </span>{thread.summary}
                {thread.ai_reason && <Tooltip content={thread.ai_reason}><button type="button" className="ml-1.5 text-muted underline decoration-dotted underline-offset-2">why sorted this way</button></Tooltip>}
              </span>
            </p>
          )}
          {entries.map((entry, i) => {
            if (hidden(entry, i))
              return i === fold!.from ? (
                <button key="fold" type="button" onClick={() => setAll(true)} className="flex h-9 w-full items-center justify-center gap-2 rounded bg-ink/[0.05] text-sm font-medium text-muted hover:text-ink">
                  <ChevronsUpDown className="size-4" aria-hidden />{plural(fold!.to - fold!.from, "earlier message")}
                </button>
              ) : null;
            if ("note" in entry) return <Note key={`n${entry.note.id}`} note={entry.note} />;
            const { message } = entry;
            return (
              <div key={message.id} ref={message.id === lastId ? newest : undefined}>
                {thread.channel === "whatsapp" ? <ChatMessage message={message} evidence={message.id === evidenceIn ? evidence : null} /> : <Message message={message} startOpen={message.id === lastId || message.id === lastInId} evidence={message.id === evidenceIn ? evidence : null} />}
              </div>
            );
          })}
          {thread.outbox.map((item) => <QueueCard key={item.id} item={item} />)}
        </div>
      </div>
      {canEdit && <Composer ref={composer} thread={thread} />}
    </div>
  );
}

const Note = ({ note }: { note: S["EventOut"] }) => (
  <section aria-label={`Internal note by ${note.actor_name}`} className="flex gap-2.5 rounded bg-flag-soft px-4 py-2.5">
    <StickyNote className="mt-0.5 size-4 shrink-0 text-flag-text" aria-hidden />
    <div className="min-w-0">
      <p className="whitespace-pre-wrap break-words">{note.text}</p>
      <p className="mt-0.5 text-xs text-muted">Internal note by {note.actor_name}, {fmtAgo(note.created_at)}</p>
    </div>
  </section>
);
