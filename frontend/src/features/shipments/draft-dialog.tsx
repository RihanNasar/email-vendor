import { useState } from "react";
import { call, client, type S } from "@/api/client";
import { keys, useAction, useCompany, useSendToast } from "@/api/hooks";
import { typeAddress } from "@/lib/address";
import { parseAddresses } from "@/features/inbox/text";
import { plural } from "@/lib/format";
import { Button, Dialog, Field, FileChip, Input, Textarea } from "@/ui";

const REFRESH = [keys.outbox, keys.threads, keys.shipments, keys.invoices];

/** A drafted email, read and changed before it goes. Closing it leaves the draft on Today. */
export function DraftDialog({ draft, onClose, title }: { draft: S["OutboxOut"] | null; onClose: () => void; title: string }) {
  if (!draft) return null;
  return <DraftForm key={draft.id} draft={draft} onClose={onClose} title={title} />;
}

function DraftForm({ draft, onClose, title }: { draft: S["OutboxOut"]; onClose: () => void; title: string }) {
  const sendToast = useSendToast();
  const undoSeconds = useCompany()?.undo_seconds;
  const [to, setTo] = useState(draft.to_emails.map(typeAddress).join(", "));
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  const path = { item_id: draft.id };
  const recipients = parseAddresses(to);
  const changed = recipients.join() !== draft.to_emails.join() || subject !== draft.subject || body !== draft.body;

  const save = async () => {
    if (changed) await call(client.PATCH("/api/v1/outbox/{item_id}", { params: { path }, body: { to: recipients, subject, body } }));
  };
  const approve = useAction<void, S["OutboxOut"]>({
    run: async () => { await save(); return call(client.POST("/api/v1/outbox/{item_id}/approve", { params: { path } })); },
    refresh: REFRESH,
    onDone: (item) => { sendToast(item); onClose(); },
  });
  const leave = useAction({ run: save, refresh: REFRESH, success: "Draft kept. It waits on Today.", onDone: onClose });
  const discard = useAction({
    run: () => call(client.POST("/api/v1/outbox/{item_id}/dismiss", { params: { path } })),
    refresh: REFRESH, success: "Draft discarded", onDone: onClose,
  });
  const busy = approve.isPending || leave.isPending || discard.isPending;
  const ready = recipients.length > 0 && subject.trim() !== "" && body.trim() !== "";

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !busy) { if (changed && ready) leave.mutate(); else onClose(); } }} size="lg" title={title}
      description="Nothing is sent until you approve it."
      footer={
        <>
          <Button variant="ghost" className="mr-auto" disabled={busy} loading={discard.isPending} onClick={() => discard.mutate()}>Discard</Button>
          <Button disabled={busy || !ready} loading={leave.isPending} onClick={() => leave.mutate()}>Keep as a draft</Button>
          <Button variant="primary" disabled={busy || !ready} loading={approve.isPending} onClick={() => approve.mutate()}>Approve and send</Button>
        </>
      }>
      <div className="space-y-4">
        {draft.first_time_recipient && (
          <p className="rounded-sm bg-flag-soft px-3 py-2 text-sm text-flag-text">You have never written to this address before. Check it is right.</p>
        )}
        <Field label="To"><Input value={to} onChange={(e) => setTo(e.target.value)} inputMode="email" autoComplete="off" /></Field>
        <Field label="Subject"><Input value={subject} onChange={(e) => setSubject(e.target.value)} /></Field>
        <Field label="Message" hint={undoSeconds ? `After you approve it you have ${plural(undoSeconds, "second")} to undo.` : undefined}>
          <Textarea rows={14} value={body} onChange={(e) => setBody(e.target.value)} />
        </Field>
        {draft.files.length > 0 && <div className="flex flex-wrap gap-2">{draft.files.map((f) => <FileChip key={f.id} file={f} />)}</div>}
      </div>
    </Dialog>
  );
}
