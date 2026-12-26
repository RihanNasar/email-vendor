import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, Bell, MessageCircle, MoreHorizontal, Plus, Server, Ship, type LucideIcon } from "lucide-react";
import { API_BASE, call, client, type S } from "@/api/client";
import { useAction, useCan } from "@/api/hooks";
import { fmtAgo, plural } from "@/lib/format";
import { Button, Confirm, CopyButton, ErrorState, Fold, IconButton, Menu, MenuItem, MenuSeparator, Panel, SkeletonRows, Tag } from "@/ui";
import { ApiKeys } from "./api-keys";
import { ConnectionDialog, LINE, SecretDialog, type Kind } from "./connection-form";
import { Locked, OWNER_ONLY, Section } from "./parts";

type Connection = S["ConnectionOut"];
export const CONNECTIONS = ["settings", "connections"];

const GROUPS: { title: string; intro: string; icon: LucideIcon; kinds: Kind[]; add: { kind: Kind; label: string }[] }[] = [
  { title: "WhatsApp inbox", intro: "Messages to your business number become conversations next to your email. Voice messages are written out, requests become quotes, and you answer from here.", icon: MessageCircle, kinds: ["whatsapp_inbox"], add: [{ kind: "whatsapp_inbox", label: "Connect a number" }] },
  { title: "Shipping lines", intro: "They tell us when cargo leaves and arrives, so nobody has to look it up. You need a key from the line's developer site.", icon: Ship, kinds: ["carrier"], add: [{ kind: "carrier", label: "Add a line" }] },
  { title: "Alerts", intro: "Only what needs a person: a problem, a delay, free time running out, a bill that is wrong.", icon: Bell, kinds: ["slack", "whatsapp"], add: [{ kind: "slack", label: "Slack" }, { kind: "whatsapp", label: "WhatsApp alerts" }] },
  { title: "Your TMS or ERP", intro: "CargoWise and SAP are connected directly. Any other system can be sent every change. When yours is down we try again for two days.", icon: Server, kinds: ["cargowise", "sap", "webhook"], add: [{ kind: "cargowise", label: "CargoWise" }, { kind: "sap", label: "SAP" }, { kind: "webhook", label: "Other" }] },
];

export function ConnectionSettings() {
  const canEdit = useCan("manage");
  if (!canEdit) return <Section title="Connections" intro="Shipping lines, alerts, and your other systems."><Locked>{OWNER_ONLY.split(".")[0]}.</Locked></Section>;
  return <Loaded />;
}

function Loaded() {
  const list = useQuery({ queryKey: CONNECTIONS, queryFn: () => call(client.GET("/api/v1/connections")), refetchInterval: 30_000 });
  const [form, setForm] = useState<{ kind: Kind; saved?: Connection } | null>(null);
  const [secret, setSecret] = useState<string | null>(null);
  return (
    <Section title="Connections" intro="WhatsApp, shipping lines, alerts, and your other systems. Keys are stored encrypted and never shown again.">
      {list.isPending ? <Panel flush><SkeletonRows rows={5} /></Panel> : list.isError ? <Panel><ErrorState error={list.error} retry={() => void list.refetch()} /></Panel> : (
        <div className="space-y-12">
          {GROUPS.map((g) => {
            const rows = list.data.filter((c) => g.kinds.includes(c.kind));
            return (
              <section key={g.title} aria-label={g.title}>
                <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
                  <div className="min-w-0 flex-1 basis-72"><h3 className="flex items-center gap-2 text-lg"><g.icon className="size-[18px] text-muted" aria-hidden />{g.title}</h3><p className="mt-1 max-w-prose text-sm text-muted">{g.intro}</p></div>
                  <div className="flex gap-2">{g.add.map((a) => <Button key={a.kind} size="sm" icon={<Plus className="size-3.5" />} onClick={() => setForm({ kind: a.kind })}>{a.label}</Button>)}</div>
                </div>
                {rows.length > 0 && <ul className="mt-3 divide-y divide-line border-t border-line">{rows.map((c) => <ConnectionRow key={c.id} connection={c} onEdit={() => setForm({ kind: c.kind, saved: c })} onSecret={setSecret} />)}</ul>}
              </section>
            );
          })}
          <ApiKeys />
        </div>
      )}
      {form && <ConnectionDialog kind={form.kind} saved={form.saved} onClose={() => setForm(null)} onSecret={setSecret} />}
      {secret && <SecretDialog title="Signing secret" value={secret} onClose={() => setSecret(null)}>Your system uses it to check that a message really comes from here. The header Purser-Signature holds a time and an HMAC-SHA256 of that time, a dot and the body.</SecretDialog>}
    </Section>
  );
}

function about(c: Connection): string {
  if (c.kind === "carrier") return c.carrier || (c.provider ? LINE[c.provider].label : "");
  if (c.kind === "whatsapp") return `WhatsApp to ${c.to_numbers?.join(", ") ?? "nobody"}`;
  if (c.kind === "whatsapp_inbox") return `${c.own_number ? `+${c.own_number}` : `Number ID ${c.phone_number_id}`}, ${c.heard_at ? `last message ${fmtAgo(`${c.heard_at}Z`)}` : "nothing received yet"}`;
  if (c.kind === "cargowise") return `CargoWise at ${c.host}. Steps and dates of shipments`;
  if (c.kind === "sap") return `SAP at ${c.host}. Approved bills, ${c.post ? "posted" : "parked"}`;
  return c.kind === "slack" ? "Slack" : (c.host ?? "");
}

/** What has to be filled in at Meta. In front until the first message is in, folded away after that. */
function Hook({ path, token, heard }: { path: string; token: string; heard: boolean }) {
  const lines: [string, string][] = [["Callback URL", `${API_BASE || window.location.origin}${path}`], ["Verify token", token]];
  const steps = (
    <div className="space-y-3 text-sm">
      <p className="max-w-prose text-muted">In your app at Meta, open WhatsApp, Configuration. Fill these in, press Verify, then subscribe to <span className="font-ref text-ink">messages</span>. If you also use the number in the WhatsApp Business app, subscribe to <span className="font-ref text-ink">smb_message_echoes</span> as well.</p>
      {lines.map(([label, value]) => <div key={label} className="flex items-center gap-3"><div className="min-w-0 flex-1"><p className="text-muted">{label}</p><p className="break-all font-ref">{value}</p></div><CopyButton text={value} label={`Copy the ${label.toLowerCase()}`} /></div>)}
    </div>
  );
  return heard ? <div className="mt-3"><Fold title="Address for Meta">{steps}</Fold></div> : <div className="mt-3 rounded bg-sunken px-4 py-3"><p className="mb-1 font-medium">One more step</p>{steps}</div>;
}

function ConnectionRow({ connection: c, onEdit, onSecret }: { connection: Connection; onEdit: () => void; onSecret: (value: string) => void }) {
  const [removing, setRemoving] = useState(false);
  const path = { connection_id: c.id };
  const refresh = [CONNECTIONS];
  const change = useAction({ run: (body: S["ConnectionPatch"]) => call(client.PATCH("/api/v1/connections/{connection_id}", { params: { path }, body })), refresh, success: (_, body) => (body.active ? "Switched on" : "Switched off") });
  const test = useAction({ run: () => call(client.POST("/api/v1/connections/{connection_id}/test", { params: { path } })), refresh });
  const retry = useAction({ run: () => call(client.POST("/api/v1/connections/{connection_id}/retry", { params: { path } })), refresh, success: "Sending them again" });
  const renew = useAction({ run: () => call(client.POST("/api/v1/connections/{connection_id}/signing-secret", { params: { path } })), onDone: (r) => onSecret(r.signing_secret) });
  const remove = useAction({ run: () => call(client.DELETE("/api/v1/connections/{connection_id}", { params: { path } })), refresh, success: "Removed", onDone: () => setRemoving(false) });
  const facts = [about(c), c.last_ok_at ? `last worked ${fmtAgo(c.last_ok_at)}` : c.active && "not used yet", c.waiting > 0 && `${plural(c.waiting, "message")} waiting`, c.failed > 0 && `${c.failed} refused`].filter(Boolean).join(", ");
  return (
    <li className="py-4">
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <p className="flex flex-wrap items-center gap-2"><span className="break-words font-medium">{c.name}</span>{!c.active ? <Tag>Off</Tag> : c.last_error ? <Tag tone="over" icon={<AlertCircle />}>Not working</Tag> : null}</p>
          <p className="break-words text-sm text-muted">{facts}</p>
          {c.active && c.last_error && <p role="alert" className="mt-1 break-words text-sm text-over">{c.last_error}</p>}
          {test.data?.ok && !test.isPending && <p role="status" className="mt-1 text-sm text-clear">{test.data.message}</p>}
        </div>
        <Button size="sm" loading={test.isPending} onClick={() => test.mutate()}>Test</Button>
        <Menu trigger={<IconButton size="sm" label={`More for ${c.name}`}><MoreHorizontal /></IconButton>}>
          <MenuItem onSelect={onEdit}>Change</MenuItem>
          <MenuItem onSelect={() => change.mutate({ active: !c.active })}>{c.active ? "Switch off" : "Switch on"}</MenuItem>
          {c.kind === "webhook" && <MenuItem onSelect={() => renew.mutate()}>New signing secret</MenuItem>}
          <MenuSeparator />
          <MenuItem danger onSelect={() => setRemoving(true)}>Remove</MenuItem>
        </Menu>
      </div>
      {c.kind === "whatsapp_inbox" && c.hook_path && <Hook path={c.hook_path} token={c.verify_token ?? ""} heard={Boolean(c.heard_at)} />}
      {c.refused.length > 0 && (
        <div className="mt-3 rounded bg-sunken px-4 py-3 text-sm">
          <div className="flex items-center justify-between gap-3"><p className="font-medium">Not taken by {c.name}</p><Button size="sm" loading={retry.isPending} onClick={() => retry.mutate()}>Send again</Button></div>
          <ul className="mt-1 space-y-1.5">{c.refused.map((r, i) => <li key={i} className="break-words">{r.what}<span className="block text-over">{r.why}</span></li>)}</ul>
        </div>
      )}
      <Confirm open={removing} onOpenChange={setRemoving} title={`Remove ${c.name}?`} action="Remove" pending={remove.isPending} onConfirm={() => remove.mutate()}>
        Its key is deleted, and messages still waiting are not sent. To pause it, switch it off instead.
      </Confirm>
    </li>
  );
}
