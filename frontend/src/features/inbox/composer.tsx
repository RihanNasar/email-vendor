import { forwardRef, useImperativeHandle, useRef, useState } from "react";
import { toast } from "sonner";
import { ChevronDown, FileStack, MessageSquareText, Reply, Send, StickyNote, Users } from "lucide-react";
import { call, client } from "@/api/client";
import { keys, useAction, useSendToast, useTemplates } from "@/api/hooks";
import { numberIn, showAddress } from "@/lib/address";
import { cn } from "@/lib/cn";
import { plural } from "@/lib/format";
import { Button, IconButton, Kbd, Menu, MenuItem } from "@/ui";
import { AttachButton, AttachedFiles, DropHint, filesFrom, useAttach } from "./attach";
import { DraftWithAi } from "./draft-with-ai";
import { GrowingTextarea } from "./growing-textarea";
import { Recipients } from "./recipients";
import { hasUnsent, useUnsent } from "./saved-text";
import { isEmail, othersOn } from "./text";
import { threadKey, type Thread } from "./use-inbox";

export interface ComposerHandle { reply: () => void; note: () => void }
type Tab = "reply" | "note";

/** Reply or internal note. Notes are a different colour and a different button, so nobody mails one by mistake. */
export const Composer = forwardRef<ComposerHandle, { thread: Thread }>(function Composer({ thread }, ref) {
  const [unsent, setUnsent] = useUnsent(thread.id);
  const [tab, setTab] = useState<Tab | null>(() => (unsent.body.trim() || unsent.files.length ? "reply" : unsent.note.trim() ? "note" : null));
  const [showCc, setShowCc] = useState(unsent.cc.length + unsent.bcc.length > 0);
  const [dragging, setDragging] = useState(false);
  const box = useRef<HTMLTextAreaElement>(null);
  const templates = useTemplates().data ?? [];
  const sendToast = useSendToast();
  const attach = useAttach((file) => setUnsentFiles((files) => [...files, file]));
  const setUnsentFiles = (change: (files: typeof unsent.files) => typeof unsent.files) => setUnsent((v) => ({ files: change(v.files) }));

  const lastIn = thread.messages.filter((m) => m.direction === "in").at(-1);
  const lastWriter = lastIn?.from_email ?? thread.contact_email ?? "";
  const to = unsent.to ?? (lastWriter ? [lastWriter] : []);
  const ours = new Set(thread.messages.filter((m) => m.direction === "out").map((m) => m.from_email.toLowerCase()));
  const others = lastIn ? othersOn(lastIn, ours).filter((a) => ![...to, ...unsent.cc].some((x) => x.toLowerCase() === a.toLowerCase())) : [];

  const open = (next: Tab) => { setTab(next); setTimeout(() => { const el = box.current; el?.focus(); el?.setSelectionRange(el.value.length, el.value.length); }); };
  useImperativeHandle(ref, () => ({ reply: () => open("reply"), note: () => open("note") }));

  const send = useAction({
    run: () => call(client.POST("/api/v1/threads/{thread_id}/reply", { params: { path: { thread_id: thread.id } }, body: { body: unsent.body.trim(), to: unsent.to ? to : undefined, cc: unsent.cc, bcc: unsent.bcc, file_ids: unsent.files.map((f) => f.id) } })),
    refresh: [keys.threads, keys.outbox],
    // Only cleared once the server has it. A failed send leaves every word where it was.
    onDone: (item) => { sendToast(item); setUnsent({ body: "", to: undefined, cc: [], bcc: [], files: [] }); setShowCc(false); setTab(null); },
  });
  const addNote = useAction({
    run: () => call(client.POST("/api/v1/threads/{thread_id}/notes", { params: { path: { thread_id: thread.id } }, body: { text: unsent.note.trim() } })),
    refresh: [threadKey(thread.id)],
    success: "Note added. Only your team can see it.",
    onDone: () => { setUnsent({ note: "" }); setTab(null); },
  });

  const chat = to.length === 1 ? numberIn(to[0]) : undefined;
  const until = thread.whatsapp_until && to[0] === thread.contact_email ? new Date(thread.whatsapp_until) : null;
  const late = Boolean(chat) && (!until || until.getTime() <= Date.now());
  const badAddress = [...to, ...unsent.cc, ...unsent.bcc].some((a) => !isEmail(a));
  const mixed = [...to, ...unsent.cc, ...unsent.bcc].length > 1 && [...to, ...unsent.cc, ...unsent.bcc].some(numberIn);
  const problem = mixed ? "A WhatsApp message goes to one number" : !to.length ? "Add someone to send this to" : badAddress ? "Fix the address marked in red" : null;
  const note = tab === "note";
  const ready = note ? Boolean(unsent.note.trim()) : Boolean(unsent.body.trim()) && !problem && !attach.isPending;
  const busy = send.isPending || addNote.isPending;
  const go = () => { if (ready && !busy) (note ? addNote : send).mutate(); };

  const insert = (text: string) => {
    const el = box.current;
    const at = el && document.activeElement === el ? el.selectionStart : unsent.body.length;
    const before = unsent.body.slice(0, at);
    setUnsent({ body: `${before}${before && !before.endsWith("\n") ? "\n\n" : ""}${text}${unsent.body.slice(at)}` });
    setTimeout(() => el?.focus());
  };

  if (!tab)
    return (
      <div className="mx-auto flex w-full max-w-[860px] shrink-0 gap-2 px-4 py-4 md:px-6 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
        <button type="button" onClick={() => open("reply")} className="flex h-11 min-w-0 flex-1 items-center gap-2.5 rounded-full border border-line bg-panel px-4 text-left text-muted hover:border-edge hover:text-ink">
          <Reply className="size-4 shrink-0" aria-hidden /><span className="min-w-0 flex-1 truncate">Reply to {thread.contact_name || (lastWriter && showAddress(lastWriter)) || "this conversation"}</span><Kbd className="hidden md:inline-flex">R</Kbd>
        </button>
        <Button className="h-11" icon={<StickyNote className="size-4" />} onClick={() => open("note")}>Note<Kbd className="hidden md:inline-flex">C</Kbd></Button>
      </div>
    );

  const tabClass = (on: boolean) => cn("flex h-9 items-center gap-1.5 border-b-2 px-2.5 text-sm font-medium focus-visible:ring-inset focus-visible:ring-offset-0", on ? "border-action text-ink" : "border-transparent text-muted hover:text-ink");
  return (
    <section aria-label={note ? "Write an internal note" : "Write a reply"}
      className={cn("relative flex max-h-[72%] shrink-0 flex-col border-t border-line pb-[env(safe-area-inset-bottom)]", note ? "bg-flag-soft" : "bg-panel")}
      onDragOver={(e) => { if (!note && e.dataTransfer.types.includes("Files")) { e.preventDefault(); setDragging(true); } }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => { setDragging(false); if (note) return; e.preventDefault(); const files = filesFrom(e.dataTransfer); if (files.length) attach.mutate(files); }}
      onKeyDown={(e) => {
        if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); go(); }
        if (e.key === "Escape" && !e.defaultPrevented) { e.preventDefault(); setTab(null); }
      }}>
      {dragging && <DropHint />}
      <div className="flex shrink-0 items-center border-b border-line px-2">
        <button type="button" aria-pressed={!note} onClick={() => open("reply")} className={tabClass(!note)}><Reply className="size-4" aria-hidden />Reply</button>
        <button type="button" aria-pressed={note} onClick={() => open("note")} className={tabClass(note)}><StickyNote className="size-4" aria-hidden />Internal note</button>
        <IconButton label="Fold away. Your text is kept" shortcut="Esc" size="sm" className="ml-auto" onClick={() => setTab(null)}><ChevronDown /></IconButton>
      </div>

      {!note && (
        <div className="shrink-0 border-b border-line px-4">
          <div className="flex items-start gap-1">
            <Recipients label="To" value={to} onChange={(v) => setUnsent({ to: v })} className="min-w-0 flex-1" />
            {!showCc && !chat && <Button size="sm" variant="ghost" className="mt-1" onClick={() => setShowCc(true)}>Cc, Bcc</Button>}
          </div>
          {showCc && <><Recipients label="Cc" value={unsent.cc} onChange={(cc) => setUnsent({ cc })} className="border-t border-line" /><Recipients label="Bcc" value={unsent.bcc} onChange={(bcc) => setUnsent({ bcc })} className="border-t border-line" /></>}
          {others.length > 0 && (
            <button type="button" onClick={() => { setUnsent({ cc: [...unsent.cc, ...others] }); setShowCc(true); }} title={others.join(", ")} className="mb-1.5 flex items-center gap-1.5 rounded-sm text-sm link">
              <Users className="size-4" aria-hidden />Reply to everyone, {plural(others.length, "more person", "more people")}
            </button>
          )}
        </div>
      )}

      {!note && late && <p className="shrink-0 border-b border-line bg-flag-soft px-4 py-2 text-sm text-flag-text">Their last message is over 24 hours old. WhatsApp now only takes a text in your approved template, on one line and without files.</p>}

      <div className="scroll-thin min-h-0 flex-1 overflow-y-auto px-4 pt-3">
        <GrowingTextarea ref={box} minRows={note || chat ? 3 : 5} aria-label={note ? "Internal note" : "Reply"} value={note ? unsent.note : unsent.body} disabled={busy}
          placeholder={note ? "A note for your team. Customers and vendors never see it." : "Write your reply"}
          onChange={(e) => setUnsent(note ? { note: e.target.value } : { body: e.target.value })}
          onPaste={(e) => { const files = filesFrom(e.clipboardData); if (!note && files.length) { e.preventDefault(); attach.mutate(files); } }}
          className="border-0 bg-transparent p-0 hover:border-0 focus-visible:ring-0 disabled:bg-transparent" />
        {!note && <div className="pt-1"><AttachedFiles files={unsent.files} pending={attach.isPending ? attach.variables : undefined} onRemove={(id) => setUnsentFiles((files) => files.filter((f) => f.id !== id))} /></div>}
      </div>

      <div className="flex shrink-0 flex-wrap items-center gap-1 px-4 py-2.5">
        {note
          ? <Button className="mr-1 border-flag-text/50" disabled={!ready} loading={addNote.isPending} icon={<StickyNote className="size-4" />} onClick={go}>Add note</Button>
          : <Button variant="primary" className="mr-1" disabled={!ready} loading={send.isPending} icon={<Send className="size-4" />} onClick={go}>Send</Button>}
        {!note && (
          <>
            <DraftWithAi thread={thread} hasText={Boolean(unsent.body.trim())} disabled={busy} onDraft={(body) => {
              const before = unsent.body;
              setUnsent({ body });
              setTimeout(() => box.current?.focus());
              if (before.trim()) toast("Your text was replaced with the draft.", { action: { label: "Undo", onClick: () => setUnsent({ body: before }) }, duration: 10_000 });
            }} />
            <AttachButton attach={attach} disabled={busy} />
            <Menu align="start" trigger={<IconButton label="Templates" disabled={busy}><FileStack /></IconButton>}>
              {templates.map((t) => <MenuItem key={t.id} icon={<MessageSquareText />} onSelect={() => insert(t.body)}>{t.name}</MenuItem>)}
              {!templates.length && <p className="max-w-56 px-2 py-2 text-sm text-muted">No templates yet. Add the replies you write most in Settings.</p>}
            </Menu>
          </>
        )}
        <span className="ml-auto text-sm text-muted" role="status">
          {!note && problem ? <span className="text-over">{problem}</span> : hasUnsent(unsent) && <span className="hidden sm:inline"><Kbd>{/Mac/.test(navigator.platform) ? "⌘" : "Ctrl"}</Kbd> <Kbd>Enter</Kbd> to {note ? "add" : "send"}</span>}
        </span>
      </div>
    </section>
  );
});
