import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { KeyRound, Plus, Trash2 } from "lucide-react";
import { API_BASE, call, client, type S } from "@/api/client";
import { useAction } from "@/api/hooks";
import { fmtAgo } from "@/lib/format";
import { Button, Checkbox, Confirm, Dialog, Field, IconButton, Input } from "@/ui";
import { SecretDialog } from "./connection-form";

const KEYS = ["settings", "api-keys"];

export function ApiKeys() {
  const list = useQuery({ queryKey: KEYS, queryFn: () => call(client.GET("/api/v1/api-keys")) });
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<S["ApiKeyOut"] | null>(null);
  const [made, setMade] = useState<string | null>(null);
  const remove = useAction({
    run: (k: S["ApiKeyOut"]) => call(client.DELETE("/api/v1/api-keys/{key_id}", { params: { path: { key_id: k.id } } })),
    refresh: [KEYS], success: "The key no longer works", onDone: () => setRemoving(null),
  });
  return (
    <section aria-label="Keys for your systems">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="min-w-0 flex-1 basis-72"><h3 className="flex items-center gap-2 text-lg"><KeyRound className="size-[18px] text-muted" aria-hidden />Keys for your systems</h3>
          <p className="mt-1 max-w-prose text-sm text-muted">With a key your TMS or ERP can read shipments and vendor bills, keep shipments up to date and hand in EDI invoices. It cannot send mail, set a price or approve a bill. <a className="link" href={`${API_BASE}/docs#/system`} target="_blank" rel="noreferrer">How to use it</a></p></div>
        <Button size="sm" icon={<Plus className="size-3.5" />} onClick={() => setAdding(true)}>Make a key</Button>
      </div>
      {list.isError && <p className="mt-3 text-sm text-over">{list.error.message}</p>}
      {!!list.data?.length && (
        <ul className="mt-3 divide-y divide-line border-t border-line">
          {list.data.map((k) => (
            <li key={k.id} className="flex items-center gap-3 py-3">
              <div className="min-w-0 flex-1"><p className="break-words font-medium">{k.name}</p><p className="text-sm text-muted"><span className="font-ref">{k.start}...</span>, {k.can_write ? "reads and changes" : "reads only"}, {k.last_used_at ? `used ${fmtAgo(k.last_used_at)}` : "never used"}</p></div>
              <IconButton label={`Remove ${k.name}`} className="text-muted" onClick={() => setRemoving(k)}><Trash2 /></IconButton>
            </li>
          ))}
        </ul>
      )}
      {adding && <NewKey onClose={() => setAdding(false)} onMade={(key) => { setAdding(false); setMade(key); }} />}
      {made && <SecretDialog title="Your new key" value={made} onClose={() => setMade(null)}>Send it with every call, as the header Authorization: Bearer, followed by the key.</SecretDialog>}
      <Confirm open={Boolean(removing)} onOpenChange={(o) => !o && setRemoving(null)} title={`Remove ${removing?.name}?`} action="Remove key" pending={remove.isPending} onConfirm={() => removing && remove.mutate(removing)}>
        Whatever uses it stops working at once.
      </Confirm>
    </section>
  );
}

function NewKey({ onClose, onMade }: { onClose: () => void; onMade: (key: string) => void }) {
  const [name, setName] = useState("");
  const [write, setWrite] = useState(false);
  const make = useAction({ run: () => call(client.POST("/api/v1/api-keys", { body: { name: name.trim(), can_write: write } })), refresh: [KEYS], onDone: (k) => onMade(k.key) });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} size="sm" title="Make a key"
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" disabled={!name.trim()} loading={make.isPending} onClick={() => make.mutate()}>Make the key</Button></>}>
      <div className="space-y-4">
        <Field label="What will use it?" hint="Changes it makes are shown under this name."><Input autoFocus maxLength={120} value={name} onChange={(e) => setName(e.target.value)} placeholder="CargoWise bridge" /></Field>
        <Checkbox label="It may also change shipments and mark approved bills as paid" checked={write} onCheckedChange={(on) => setWrite(on === true)} />
      </div>
    </Dialog>
  );
}
