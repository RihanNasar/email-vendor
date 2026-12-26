import { useState, type FormEvent, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { call, client, type S } from "@/api/client";
import { useAction } from "@/api/hooks";
import { BridgeFields, bridgeOf, type Bridge } from "./bridge-fields";
import { Button, Checkbox, CopyButton, Dialog, Field, Fold, Input, Select } from "@/ui";

export type Kind = S["ConnectionOut"]["kind"];
type Provider = NonNullable<S["ConnectionOut"]["provider"]>;
type Topic = S["TopicOut"]["key"];

export const LINE: Record<Provider, { label: string; id?: string; key: string; help: string }> = {
  maersk: { label: "Maersk", id: "Consumer key", key: "Consumer secret", help: "Make an app on developer.maersk.com and ask for access to Track & Trace." },
  hapag: { label: "Hapag-Lloyd", id: "Client ID", key: "Client secret", help: "Subscribe to Track & Trace on Hapag-Lloyd's API portal." },
  cma: { label: "CMA CGM", key: "API key", help: "Ask for Track & Trace on CMA CGM's API portal." },
  dcsa: { label: "Another line", key: "API key", help: "Works with any line that follows the DCSA Track & Trace standard and signs in with one key." },
};
const TITLE: Record<Kind, string> = { carrier: "Shipping line", slack: "Slack", whatsapp: "WhatsApp alerts", whatsapp_inbox: "your WhatsApp number", webhook: "Your system", cargowise: "CargoWise", sap: "SAP" };
const NAME: Record<Kind, string> = { carrier: "", slack: "Slack", whatsapp: "WhatsApp alerts", whatsapp_inbox: "WhatsApp", webhook: "Our TMS", cargowise: "CargoWise", sap: "SAP" };

interface Props { kind: Kind; saved?: S["ConnectionOut"]; onClose: () => void; onSecret: (value: string) => void }

export function ConnectionDialog({ kind, saved, onClose, onSecret }: Props) {
  // CargoWise and SAP hear about what they can use. There is nothing to choose.
  const fixed = kind === "cargowise" || kind === "sap", chat = kind === "whatsapp_inbox";
  const topics = useQuery({ queryKey: ["settings", "topics"], queryFn: () => call(client.GET("/api/v1/connections/topics")), enabled: kind !== "carrier" && !fixed && !chat });
  const [picked, setPicked] = useState<Topic[] | null>(saved?.topics ?? null);
  const [text, setText] = useState({
    name: saved?.name ?? NAME[kind], provider: (saved?.provider ?? "maersk") as Provider, carrier: saved?.carrier ?? "", scac: saved?.scac ?? "", header_name: saved?.header_name ?? "",
    phone_number_id: saved?.phone_number_id ?? "", to_numbers: saved?.to_numbers?.join(", ") ?? "", template: saved?.template ?? "", language: saved?.language ?? "en",
    url: "", header_value: "", token: "", app_secret: "", client_id: "", client_secret: "",
  });
  const set = (patch: Partial<typeof text>) => setText((t) => ({ ...t, ...patch }));
  const bind = (key: Exclude<keyof typeof text, "provider">) => ({ value: text[key], onChange: (e: { target: { value: string } }) => set({ [key]: e.target.value }) });
  // Systems start with everything, a chat only with what needs a person.
  const chosen = picked ?? (topics.data ?? []).filter((t) => t.alert || kind === "webhook").map((t) => t.key);
  const [bridge, setBridge] = useState<Bridge>(() => bridgeOf(saved));
  const line = LINE[text.provider];
  const own = kind === "carrier" && text.provider === "dcsa";
  const kept = saved ? "Saved. Leave empty to keep it" : undefined;

  const save = useAction({
    run: async () => {
      const filled = (value: string) => value.trim() || undefined;
      const body: S["ConnectionPatch"] = {
        name: text.name.trim() || (kind === "carrier" ? (own ? text.carrier.trim() : line.label) : NAME[kind]),
        ...(kind !== "carrier" && !fixed && !chat && { topics: chosen }),
        ...((kind === "webhook" || kind === "slack" || fixed || own) && { url: filled(text.url) }),
        ...(kind === "webhook" && { header_name: text.header_name.trim(), header_value: filled(text.header_value) }),
        ...(fixed && bridge),
        ...(kind === "whatsapp" && {
          phone_number_id: filled(text.phone_number_id), token: filled(text.token), template: filled(text.template), language: filled(text.language),
          to_numbers: text.to_numbers.split(/[,;\n]/).map((n) => n.replace(/[^\d+]/g, "")).filter(Boolean),
        }),
        ...(chat && { phone_number_id: filled(text.phone_number_id), token: filled(text.token), app_secret: filled(text.app_secret), template: filled(text.template), language: filled(text.language) }),
        ...(kind === "carrier" && {
          provider: text.provider, client_id: filled(text.client_id), client_secret: filled(text.client_secret),
          ...(own && { carrier: text.carrier.trim(), scac: text.scac.trim().toUpperCase(), header_name: text.header_name.trim() }),
        }),
      };
      if (saved) { await call(client.PATCH("/api/v1/connections/{connection_id}", { params: { path: { connection_id: saved.id } }, body })); return null; }
      return (await call(client.POST("/api/v1/connections", { body: { ...body, kind, name: body.name! } }))).signing_secret;
    },
    refresh: [["settings", "connections"]],
    success: saved ? "Saved" : chat ? "Added. Now fill in the address at Meta." : "Added. Press Test to try it.",
    onDone: (secret) => { onClose(); if (secret) onSecret(secret); },
  });
  const submit = (e: FormEvent) => { e.preventDefault(); save.mutate(); };
  const hidden = { type: "password", autoComplete: "new-password", placeholder: kept } as const;

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={saved ? `Change ${saved.name}` : `Add ${kind === "webhook" ? "your system" : kind === "carrier" ? "a shipping line" : TITLE[kind]}`}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button type="submit" form="connection-form" variant="primary" loading={save.isPending}>{saved ? "Save changes" : "Add"}</Button></>}>
      <form id="connection-form" noValidate onSubmit={submit} className="space-y-4">
        {kind === "carrier" && <>
          <Field label="Shipping line" hint={line.help}><Select value={text.provider} onChange={(e) => set({ provider: e.target.value as Provider })}>{(Object.keys(LINE) as Provider[]).map((p) => <option key={p} value={p}>{LINE[p].label}</option>)}</Select></Field>
          {own && <>
            <Field label="Name of the line" hint="As it stands on your shipments, so we know which are theirs."><Input {...bind("carrier")} maxLength={120} /></Field>
            <Field label="Address of their tracking service" hint={saved?.host ? `Now at ${saved.host}. Leave empty to keep it.` : "Ends in /events"}><Input {...bind("url")} inputMode="url" autoCapitalize="none" spellCheck={false} placeholder="https://" /></Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Header for the key"><Input {...bind("header_name")} autoCapitalize="none" spellCheck={false} placeholder="X-Api-Key" /></Field>
              <Field label="Line code" optional hint="Four letters their B/L numbers begin with"><Input {...bind("scac")} maxLength={4} className="font-ref uppercase" /></Field>
            </div>
          </>}
          {line.id && <Field label={line.id}><Input {...bind("client_id")} {...hidden} /></Field>}
          <Field label={line.key}><Input {...bind("client_secret")} {...hidden} /></Field>
        </>}
        {kind === "slack" && <Field label="Webhook address" hint={<>In Slack, add an app with <a className="link" href="https://api.slack.com/messaging/webhooks" target="_blank" rel="noreferrer">an incoming webhook</a>, choose the channel and copy the address.</>}><Input {...bind("url")} {...hidden} /></Field>}
        {kind === "whatsapp" && <>
          <p className="max-w-prose text-sm text-muted">You need a WhatsApp Business account, and a message template that Meta has approved with one gap for the text, such as "Shipment alert: {"{{1}}"} Please have a look."</p>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Phone number ID"><Input {...bind("phone_number_id")} inputMode="numeric" className="num" /></Field>
            <Field label="Access token"><Input {...bind("token")} {...hidden} /></Field>
            <Field label="Template name"><Input {...bind("template")} autoCapitalize="none" spellCheck={false} placeholder="shipment_alert" /></Field>
            <Field label="Template language"><Input {...bind("language")} autoCapitalize="none" spellCheck={false} placeholder="en" /></Field>
          </div>
          <Field label="Write to" hint="Numbers with the country code, separated by commas"><Input {...bind("to_numbers")} inputMode="tel" placeholder="+971 50 123 4567" /></Field>
        </>}
        {chat && <>
          <p className="max-w-prose text-sm text-muted">You need a number on WhatsApp Business (Cloud API). All of this is in your app at <a className="link" href="https://developers.facebook.com/apps" target="_blank" rel="noreferrer">developers.facebook.com</a>. After adding it here you get an address to fill in there.</p>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Phone number ID" hint="Under WhatsApp, API setup"><Input {...bind("phone_number_id")} inputMode="numeric" className="num" /></Field>
            <Field label="App secret" hint="Under App settings, Basic"><Input {...bind("app_secret")} {...hidden} /></Field>
          </div>
          <Field label="Access token" hint="A permanent one, of a system user. The one on the setup page stops after a day."><Input {...bind("token")} {...hidden} /></Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Template name" optional hint={'To write first, or after 24 hours. Approved, with one gap: "Message from us: {{1}} Thank you."'}><Input {...bind("template")} autoCapitalize="none" spellCheck={false} placeholder="message_from_us" /></Field>
            <Field label="Template language" optional><Input {...bind("language")} autoCapitalize="none" spellCheck={false} placeholder="en" /></Field>
          </div>
        </>}
        {kind === "webhook" && <>
          <Field label="Address in your system" hint={saved?.host ? `Now at ${saved.host}. Leave empty to keep it.` : "Has to be reachable from the internet, over https"}><Input {...bind("url")} inputMode="url" autoCapitalize="none" spellCheck={false} placeholder="https://" /></Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Extra header" optional hint="If your gateway asks for a key"><Input {...bind("header_name")} autoCapitalize="none" spellCheck={false} placeholder="X-Api-Key" /></Field>
            <Field label="Its value" optional><Input {...bind("header_value")} {...hidden} /></Field>
          </div>
        </>}
        {fixed && <BridgeFields kind={kind} saved={saved} value={bridge} onChange={(patch) => setBridge((b) => ({ ...b, ...patch }))} url={bind("url")} />}
        <Field label="Name" optional><Input {...bind("name")} maxLength={120} placeholder={kind === "carrier" && !own ? line.label : undefined} /></Field>
        {kind !== "carrier" && !fixed && !chat && (kind === "webhook"
          ? <Fold title="What it hears about" note={`${chosen.length} of ${topics.data?.length ?? 0}`}><Topics all={topics.data} chosen={chosen} onChange={setPicked} /></Fold>
          : <fieldset><legend className="mb-2 text-sm font-medium">Tell us when</legend><Topics all={topics.data?.filter((t) => t.alert || chosen.includes(t.key) || t.key === "quote.won")} chosen={chosen} onChange={setPicked} /></fieldset>)}
      </form>
    </Dialog>
  );
}

function Topics({ all = [], chosen, onChange }: { all?: S["TopicOut"][]; chosen: Topic[]; onChange: (next: Topic[]) => void }) {
  return <div className="space-y-2.5">{all.map((t) => <Checkbox key={t.key} label={t.label} checked={chosen.includes(t.key)} onCheckedChange={(on) => onChange(on === true ? [...chosen, t.key] : chosen.filter((k) => k !== t.key))} />)}</div>;
}

/** Shown this once. Closing it is the last chance to copy it. */
export function SecretDialog({ title, value, children, onClose }: { title: string; value: string; children: ReactNode; onClose: () => void }) {
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} size="sm" title={title} description="Copy it now. It is not shown again." footer={<Button variant="primary" onClick={onClose}>I have copied it</Button>}>
      <div className="space-y-4">
        <p className="break-all rounded bg-sunken px-3 py-2.5 font-ref text-sm">{value}</p>
        <CopyButton text={value} label="Copy">Copy</CopyButton>
        <p className="text-sm text-muted">{children}</p>
      </div>
    </Dialog>
  );
}
