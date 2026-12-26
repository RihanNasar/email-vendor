import { useState } from "react";
import { call, client, type S } from "@/api/client";
import { useAction } from "@/api/hooks";
import { todayIso } from "@/features/shipments/dates";
import { PROBLEM_KIND } from "@/lib/labels";
import { Button, Dialog, Field, Input, Select, Textarea } from "@/ui";

type Kind = S["PublicProblemIn"]["kind"];
const KINDS: Kind[] = ["driver", "vehicle", "road", "weather", "missed_pickup", "port", "missed_departure", "customs", "damage", "other"];

interface Props { token: string; job: S["PublicHubJob"]; next?: string; onHub: (hub: S["PublicHub"]) => void; onClose: () => void }

export function HubProblemDialog({ token, job, next, onHub, onClose }: Props) {
  const [kind, setKind] = useState<Kind>("driver");
  const [note, setNote] = useState("");
  const [day, setDay] = useState("");
  const missing = kind === "other" && !note.trim();
  const send = useAction<void, S["PublicHub"]>({
    run: () => call(client.POST("/api/v1/public/hub/{token}/problem", { params: { path: { token } }, body: { shipment_id: job.shipment_id, kind, note: note.trim() || null, new_date: day || null } })),
    success: "Thank you for telling us",
    onDone: (hub) => { onHub(hub); onClose(); },
  });
  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose(); }} size="sm" title={`${job.ref}: what went wrong?`} description="Telling us early gives us time to help."
      footer={<Button size="lg" variant="primary" className="max-sm:w-full" disabled={missing} loading={send.isPending} onClick={() => send.mutate()}>Tell them</Button>}>
      <div className="space-y-4">
        <Field label="What is it?"><Select value={kind} onChange={(e) => setKind(e.target.value as Kind)}>{KINDS.map((k) => <option key={k} value={k}>{PROBLEM_KIND[k]}</option>)}</Select></Field>
        <Field label="In your words" optional={kind !== "other"}><Textarea rows={2} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Where the cargo is, and what you are doing about it" /></Field>
        {next && <Field label={`New date for "${next.toLowerCase()}"`} optional><Input type="date" className="h-11" min={todayIso()} value={day} onChange={(e) => setDay(e.target.value)} /></Field>}
      </div>
    </Dialog>
  );
}
