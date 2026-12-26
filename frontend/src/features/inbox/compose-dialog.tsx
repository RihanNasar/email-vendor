import { useState } from "react";
import { FileStack, MessageSquareText, Send } from "lucide-react";
import { call, client } from "@/api/client";
import { keys, useAction, useSendToast, useTemplates } from "@/api/hooks";
import { numberIn } from "@/lib/address";
import { Button, Dialog, IconButton, Input, Menu, MenuItem } from "@/ui";
import { AttachButton, AttachedFiles, filesFrom, useAttach } from "./attach";
import { GrowingTextarea } from "./growing-textarea";
import { Recipients } from "./recipients";
import { useUnsent } from "./saved-text";
import { isEmail } from "./text";

export interface ComposeStart { to?: string[]; cc?: string[]; subject?: string; body?: string }

export function ComposeDialog({ start, onClose }: { start: ComposeStart | null; onClose: () => void }) {
  return start && <Compose start={start} onClose={onClose} />;
}

function Compose({ start, onClose }: { start: ComposeStart; onClose: () => void }) {
  // Only a blank mail is kept between openings; one started from something else is not.
  const blank = !start.to && !start.subject && !start.body;
  const [unsent, setUnsent] = useUnsent("new");
  const [to, setTo] = useState(start.to ?? (blank ? unsent.to : undefined) ?? []);
  const [cc, setCc] = useState(start.cc ?? (blank ? unsent.cc : []));
  const [subject, setSubject] = useState(start.subject ?? (blank ? unsent.note : ""));
  const [body, setBody] = useState(start.body ?? (blank ? unsent.body : ""));
  const [files, setFiles] = useState(blank ? unsent.files : []);
  const [showCc, setShowCc] = useState(cc.length > 0);
  const templates = useTemplates().data ?? [];
  const attach = useAttach((file) => setFiles((all) => [...all, file]));
  const sendToast = useSendToast();
  // The note field holds the subject here: a new mail has no notes.
  const keep = () => { if (blank) setUnsent({ to: to.length ? to : undefined, cc, note: subject, body, files }); };
  const close = () => { keep(); setTimeout(onClose); };
  const send = useAction({
    run: () => call(client.POST("/api/v1/mail/compose", { body: { to, cc, bcc: [], subject: chat ? "WhatsApp" : subject.trim(), body: body.trim(), file_ids: files.map((f) => f.id) } })),
    refresh: [keys.threads, keys.outbox],
    onDone: (item) => { sendToast(item); if (blank) setUnsent({ to: undefined, cc: [], note: "", body: "", files: [] }); setTimeout(onClose); },
  });
  const chat = to.length === 1 && Boolean(numberIn(to[0]));
  const problem = [...to, ...cc].length > 1 && [...to, ...cc].some(numberIn) ? "A WhatsApp message goes to one number" : !to.length ? "Add someone to send this to" : [...to, ...cc].some((a) => !isEmail(a)) ? "Fix the address marked in red" : !chat && !subject.trim() ? "Add a subject" : !body.trim() ? "Write a message" : null;
  const go = () => { if (!problem && !send.isPending && !attach.isPending) send.mutate(); };
  return (
    <Dialog open onOpenChange={(open) => { if (!open) close(); }} title="New message" size="lg" footer={
      <div className="flex w-full items-center gap-1">
        <Button variant="primary" disabled={Boolean(problem) || attach.isPending} loading={send.isPending} icon={<Send className="size-4" />} onClick={go}>Send</Button>
        <AttachButton attach={attach} />
        <Menu align="start" trigger={<IconButton label="Templates"><FileStack /></IconButton>}>
          {templates.map((t) => <MenuItem key={t.id} icon={<MessageSquareText />} onSelect={() => setBody((b) => (b.trim() ? `${b.trimEnd()}\n\n${t.body}` : t.body))}>{t.name}</MenuItem>)}
          {!templates.length && <p className="max-w-56 px-2 py-2 text-sm text-muted">No templates yet. Add the replies you write most in Settings.</p>}
        </Menu>
        <span className="ml-auto text-sm text-muted">{(to.length > 0 || body) && problem}</span>
      </div>
    }>
      <div onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); go(); } }}>
        <div className="divide-y divide-line border-b border-line">
          <div className="flex items-start"><Recipients label="To" value={to} onChange={setTo} autoFocus={!start.to} className="min-w-0 flex-1" />{!showCc && !chat && <Button size="sm" variant="ghost" className="mt-1" onClick={() => setShowCc(true)}>Cc</Button>}</div>
          {showCc && <Recipients label="Cc" value={cc} onChange={setCc} />}
          {!chat && <label className="flex items-center"><span className="sr-only">Subject</span>
            <Input value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="Subject" maxLength={500} className="border-0 px-0 font-medium focus-visible:ring-0" />
          </label>}
        </div>
        <GrowingTextarea aria-label="Message" minRows={11} value={body} onChange={(e) => setBody(e.target.value)} placeholder="Write your message"
          onPaste={(e) => { const pasted = filesFrom(e.clipboardData); if (pasted.length) { e.preventDefault(); attach.mutate(pasted); } }} className="mt-3 border-0 p-0 focus-visible:ring-0" />
        <AttachedFiles files={files} pending={attach.isPending ? attach.variables : undefined} onRemove={(id) => setFiles((all) => all.filter((f) => f.id !== id))} />
      </div>
    </Dialog>
  );
}
