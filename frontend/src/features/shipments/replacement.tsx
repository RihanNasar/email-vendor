import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import type { S } from "@/api/client";
import { plural } from "@/lib/format";
import { Button, Checkbox, Dialog, ErrorState, Field, SkeletonRows, Textarea } from "@/ui";
import { useReplacements, type ShipmentActions } from "./data";

/** Asks other vendors to take over. Each gets an email of their own, and none leaves before it is approved. */
export function ReplacementDialog({ shipment: s, actions, onClose }: { shipment: S["ShipmentOut"]; actions: ShipmentActions; onClose: () => void }) {
  const found = useReplacements(s.id);
  const navigate = useNavigate();
  const [picked, setPicked] = useState<number[]>([]);
  const [note, setNote] = useState("");
  const toggle = (id: number) => setPicked((now) => (now.includes(id) ? now.filter((x) => x !== id) : [...now, id]));
  const ask = () => actions.askReplacements.mutate({ partner_ids: picked, note: note.trim() || null }, {
    onSuccess: (items) => {
      onClose();
      toast.success(items.length === 1 ? "The email is written. Approve it to send." : `${items.length} emails are written. Approve them to send.`, { action: { label: "Open", onClick: () => navigate(`/approvals?id=${items[0].id}`) } });
    },
  });
  const rows = found.data ?? [];
  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }} title="Find someone else" description={`They see the route, the cargo and the date. Not the customer, not the price, and not that ${s.partner?.company ?? "someone"} has it now.`}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" disabled={!picked.length} loading={actions.askReplacements.isPending} onClick={ask}>{picked.length ? `Write to ${plural(picked.length, "vendor")}` : "Choose a vendor"}</Button></>}>
      {found.isPending ? <SkeletonRows rows={3} />
        : found.isError ? <ErrorState error={found.error} retry={() => void found.refetch()} />
        : !rows.length ? <p className="py-4 text-muted">No other vendor fits this job. <Link to="/vendors" className="link">Add one</Link>, with the lanes and the kind of transport they do.</p>
        : (
          <div className="space-y-5">
            <ul className="divide-y divide-line">
              {rows.map((r) => {
                const stopped = r.already_asked || Boolean(r.blocked_reason);
                return (
                  <li key={r.partner.id} className="relative flex items-start gap-3 py-3">
                    <Checkbox className="mt-0.5 after:absolute after:inset-0" aria-label={`Ask ${r.partner.company}`} disabled={stopped} checked={r.already_asked || picked.includes(r.partner.id)} onCheckedChange={() => toggle(r.partner.id)} />
                    <span className="min-w-0"><span className="block font-medium">{r.partner.company}</span><span className={r.blocked_reason ? "block text-sm text-over" : "block text-sm text-muted"}>{r.blocked_reason ?? (r.already_asked ? "Already asked" : r.reasons.join(". ") || "No history yet")}</span></span>
                  </li>
                );
              })}
            </ul>
            <Field label="Anything they should know?" optional><Textarea rows={2} maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} placeholder="The warehouse closes at 18:00" /></Field>
          </div>
        )}
    </Dialog>
  );
}
