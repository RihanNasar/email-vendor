import { useState } from "react";
import { call, client, type S } from "@/api/client";
import { keys, useAction, useSendToast } from "@/api/hooks";
import { Button, Dialog, Field, Input, Textarea } from "@/ui";
import { typeAddress } from "@/lib/address";
import { parseAddresses } from "@/features/inbox/text";


/** A drafted mail to read, change and send. Closing keeps it waiting on Today. */
export function DraftDialog({ draft, onClose, title = "Ask the customer" }: { draft: S["OutboxOut"]; onClose: () => void; title?: string }) {
  const [to, setTo] = useState(draft.to_emails.map(typeAddress).join(", "));
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  const sendToast = useSendToast();
  const path = { item_id: draft.id };
  const changed = to !== draft.to_emails.map(typeAddress).join(", ") || subject !== draft.subject || body !== draft.body;
  const saveDraft = () => (changed ? call(client.PATCH("/api/v1/outbox/{item_id}", { params: { path }, body: { to: parseAddresses(to), subject, body } })) : Promise.resolve(draft));

  const refresh = [keys.outbox, keys.quotes, keys.threads];
  const send = useAction<void, S["OutboxOut"]>({
    run: async () => { await saveDraft(); return call(client.POST("/api/v1/outbox/{item_id}/approve", { params: { path } })); },
    refresh, onDone: (item) => { sendToast(item); onClose(); },
  });
  const keep = useAction<void, S["OutboxOut"]>({ run: saveDraft, refresh, success: "Kept as a draft. It waits on Today.", onDone: onClose });
  const discard = useAction<void, S["OutboxOut"]>({ run: () => call(client.POST("/api/v1/outbox/{item_id}/dismiss", { params: { path } })), refresh, success: "Draft discarded", onDone: onClose });
  const busy = send.isPending || keep.isPending || discard.isPending;

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !busy) { if (changed) keep.mutate(); else onClose(); } }} size="lg" title={title} description="Nothing is sent until you press send. Close this and it waits on Today."
      footer={
        <>
          <Button variant="ghost" className="mr-auto" loading={discard.isPending} disabled={busy} onClick={() => discard.mutate()}>Discard</Button>
          <Button loading={keep.isPending} disabled={busy} onClick={() => keep.mutate()}>Keep as draft</Button>
          <Button variant="primary" loading={send.isPending} disabled={busy || !body.trim() || !parseAddresses(to).length} onClick={() => send.mutate()}>Send</Button>
        </>
      }>
      <div className="space-y-3">
        <Field label="To"><Input value={to} onChange={(e) => setTo(e.target.value)} /></Field>
        <Field label="Subject"><Input value={subject} onChange={(e) => setSubject(e.target.value)} /></Field>
        <Field label="Message"><Textarea rows={12} value={body} onChange={(e) => setBody(e.target.value)} /></Field>
      </div>
    </Dialog>
  );
}
