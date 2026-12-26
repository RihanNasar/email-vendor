import { useState } from "react";
import type { S } from "@/api/client";
import { Button, Input, Kbd } from "@/ui";
import { isEmail } from "@/features/inbox/text";
import { Recipients } from "@/features/inbox/recipients";
import { GrowingTextarea } from "@/features/inbox/growing-textarea";
import type { Item } from "./use-outbox";

/** Edits a draft where it stands. Used in Approvals and inside a conversation. */
export function DraftEditor({ item, onSend, onSave, onCancel, busy }: { item: Item; onSend: (patch: S["OutboxPatch"]) => void; onSave: (patch: S["OutboxPatch"]) => void; onCancel: () => void; busy: boolean }) {
  const [to, setTo] = useState(item.to_emails);
  const [cc, setCc] = useState(item.cc_emails);
  const [subject, setSubject] = useState(item.subject);
  const [body, setBody] = useState(item.body);
  const problem = !to.length ? "Add someone to send this to" : [...to, ...cc].some((a) => !isEmail(a)) ? "Fix the address marked in red" : !body.trim() ? "The message is empty" : null;
  const patch = { to, cc, subject, body };
  return (
    <div className="space-y-3" onKeyDown={(e) => {
      if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && !problem && !busy) { e.preventDefault(); onSend(patch); }
      if (e.key === "Escape" && !e.defaultPrevented) { e.stopPropagation(); onCancel(); }
    }}>
      <div className="divide-y divide-line rounded border border-edge/60 px-3">
        <Recipients label="To" value={to} onChange={setTo} />
        <Recipients label="Cc" value={cc} onChange={setCc} />
      </div>
      <Input aria-label="Subject" value={subject} onChange={(e) => setSubject(e.target.value)} className="font-medium" />
      <GrowingTextarea aria-label="Message" autoFocus value={body} onChange={(e) => setBody(e.target.value)} minRows={8} />
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="primary" loading={busy} disabled={Boolean(problem)} onClick={() => onSend(patch)}>Save and send<Kbd className="ml-1 hidden md:inline-flex">Ctrl Enter</Kbd></Button>
        <Button disabled={Boolean(problem) || busy} onClick={() => onSave(patch)}>Save for later</Button>
        <Button variant="ghost" disabled={busy} onClick={onCancel}>Cancel</Button>
        {problem && <span className="text-sm text-over" role="status">{problem}</span>}
      </div>
    </div>
  );
}
