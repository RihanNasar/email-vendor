import { useState, type FormEvent, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, Check, FlaskConical } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { useAction, useIsOwner } from "@/api/hooks";
import { fmtAgo } from "@/lib/format";
import { Button, ErrorState, Input, Panel, Segmented, SkeletonRows, Tag } from "@/ui";
import { Group, Locked, OWNER_ONLY, Row, Section } from "./parts";
import { UnsavedGuard } from "./use-unsaved";

type Mailbox = S["MailboxOut"];
type Provider = "gmail" | "outlook" | "other";
interface Form { email_address: string; password: string; imap_server: string; imap_port: string; smtp_server: string; smtp_port: string }

const PRESET = {
  gmail: { imap_server: "imap.gmail.com", imap_port: "993", smtp_server: "smtp.gmail.com", smtp_port: "587" },
  outlook: { imap_server: "outlook.office365.com", imap_port: "993", smtp_server: "smtp.office365.com", smtp_port: "587" },
};
const link = "text-action underline underline-offset-2 hover:no-underline";
const HELP: Record<Provider, ReactNode> = {
  gmail: (
    <ol className="list-decimal space-y-1 pl-5">
      <li>Turn on 2-Step Verification for the Google account.</li>
      <li>Open <a className={link} href="https://myaccount.google.com/apppasswords" target="_blank" rel="noreferrer">myaccount.google.com/apppasswords</a> and create an app password.</li>
      <li>Paste its 16 letters below. Your normal Google password will not work.</li>
    </ol>
  ),
  outlook: <p>This may not work. Microsoft has switched off password sign-in for mail apps for many Microsoft 365 and Outlook.com accounts, and this app cannot use Microsoft's newer sign-in yet. Test it first. If it is refused, ask your IT team, or forward the address to a mailbox elsewhere.</p>,
  other: <p>Your mail provider or IT team can tell you the server names. Look for "IMAP and SMTP settings". Port 993 is usual for receiving, and 587 or 465 for sending.</p>,
};

const providerOf = (server: string): Provider => (/gmail|googlemail/.test(server) ? "gmail" : /office365|outlook/.test(server) ? "outlook" : "other");
const toForm = (m: Mailbox): Form => ({ email_address: m.email_address, password: "", imap_server: m.imap_server, imap_port: String(m.imap_port), smtp_server: m.smtp_server, smtp_port: String(m.smtp_port) });

export function MailboxSettings() {
  const query = useQuery({ queryKey: ["settings", "mailbox"], queryFn: () => call(client.GET("/api/v1/settings/mailbox")), refetchInterval: 30_000 });
  return (
    <Section title="Mailbox" intro="Mail to this address becomes conversations here, and everything you send goes out from it.">
      {query.isPending ? <Panel flush><SkeletonRows rows={5} /></Panel> : query.isError ? <Panel><ErrorState error={query.error} retry={() => void query.refetch()} /></Panel> : <><Status box={query.data} /><MailboxForm saved={query.data} /></>}
    </Section>
  );
}

function Status({ box }: { box: Mailbox }) {
  return (
    <div className="mb-4 space-y-3">
      {box.transport === "console" && (
        <p className="flex items-start gap-2.5 rounded bg-transit-soft px-3 py-2.5 text-transit"><FlaskConical className="mt-0.5 size-4 shrink-0" aria-hidden /><span><strong className="font-semibold">Demo mode.</strong> Mail is recorded here and not sent, and no mail is collected. Whoever runs the server turns real mail on by setting MAIL_TRANSPORT to smtp.</span></p>
      )}
      {box.connected && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          {box.last_error ? <Tag tone="over" icon={<AlertCircle />}>Not working</Tag> : <Tag tone={box.last_sync_at ? "clear" : "neutral"} icon={box.last_sync_at ? <Check /> : undefined}>{box.last_sync_at ? "Working" : "Waiting for the first check"}</Tag>}
          <span className="font-medium">{box.email_address}</span>
          <span className="text-sm text-muted">{box.last_sync_at ? `Last checked ${fmtAgo(box.last_sync_at)}` : "Not checked yet"}</span>
        </div>
      )}
      {box.last_error && <p role="alert" className="rounded bg-over-soft px-3 py-2.5 text-over">{box.last_error}</p>}
    </div>
  );
}

function MailboxForm({ saved }: { saved: Mailbox }) {
  const owner = useIsOwner();
  const [start, setStart] = useState(() => toForm(saved));
  const [form, setForm] = useState(start);
  const [provider, setProvider] = useState<Provider>(() => providerOf(saved.imap_server));
  const [tried, setTried] = useState(false);
  const change = (patch: Partial<Form>) => { test.reset(); setForm((f) => ({ ...f, ...patch })); };
  const dirty = JSON.stringify(form) !== JSON.stringify(start);

  // The server never sends a saved password to a new address or server, so it has to be typed again.
  const moved = form.email_address.trim().toLowerCase() !== start.email_address.toLowerCase() || form.imap_server.trim() !== start.imap_server || form.smtp_server.trim() !== start.smtp_server;
  const canKeep = saved.has_password && !moved;
  const badPort = (p: string) => (/^\d+$/.test(p) && Number(p) >= 1 && Number(p) <= 65535 ? undefined : "Enter a port number, like 993");
  const errors = {
    email_address: /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email_address.trim()) ? undefined : "Enter the full email address",
    password: form.password || canKeep ? undefined : saved.has_password ? "Enter the password again, because the address or server changed" : "Enter the password",
    imap_server: form.imap_server.trim() ? undefined : "Enter the server for receiving",
    smtp_server: form.smtp_server.trim() ? undefined : "Enter the server for sending",
    imap_port: badPort(form.imap_port),
    smtp_port: badPort(form.smtp_port),
  };
  const body = (): S["MailboxIn"] => ({ email_address: form.email_address.trim(), password: form.password || null, imap_server: form.imap_server.trim(), imap_port: Number(form.imap_port), smtp_server: form.smtp_server.trim(), smtp_port: Number(form.smtp_port) });

  const save = useAction({
    run: () => call(client.PUT("/api/v1/settings/mailbox", { body: body() })),
    refresh: [["settings", "mailbox"]],
    success: "Mailbox saved",
    onDone: (box) => { const next = toForm(box); setStart(next); setForm(next); setTried(false); },
  });
  const test = useAction({
    run: () => call(client.POST("/api/v1/settings/mailbox/test", { body: body() })),
    onDone: (result) => { if (result.ok) save.mutate(); },
  });
  const failed = test.data && !test.data.ok ? test.data.message : null;
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setTried(true);
    if (!Object.values(errors).some(Boolean)) return test.mutate();
    const node = e.currentTarget;
    window.setTimeout(() => node.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus(), 0);
  };
  const pick = (next: Provider) => { setProvider(next); change(next !== "other" ? PRESET[next] : providerOf(form.imap_server) !== "other" ? { ...PRESET.gmail, imap_server: "", smtp_server: "" } : {}); };
  const bind = (key: keyof Form) => ({ value: form[key], onChange: (e: { target: { value: string } }) => change({ [key]: e.target.value }) });
  const show = (key: keyof typeof errors) => (tried ? errors[key] : undefined);
  const servers = provider === "other";

  return (
    <form noValidate onSubmit={submit}>
      {!owner && <Locked>{OWNER_ONLY}</Locked>}
      <UnsavedGuard when={dirty} />
      <fieldset disabled={!owner} className="min-w-0">
        <Panel flush>
          <Group title="Where is the mailbox?">
            <div className="mt-2"><Segmented label="Provider" value={provider} disabled={!owner} onChange={pick} options={[{ value: "gmail", label: "Gmail" }, { value: "outlook", label: "Outlook" }, { value: "other", label: "Other" }]} /></div>
            <div className="mt-3 max-w-prose text-muted">{HELP[provider]}</div>
          </Group>
          <Group title="Sign-in">
            <Row label="Email address" error={show("email_address")}><Input type="email" autoComplete="off" {...bind("email_address")} /></Row>
            <Row label={provider === "gmail" ? "App password" : "Password"} error={show("password")} hint={canKeep ? "Leave blank to keep the saved one" : "Stored encrypted and never shown again"}>
              <Input type="password" autoComplete="new-password" placeholder={canKeep ? "Saved" : undefined} {...bind("password")} />
            </Row>
          </Group>
          {servers ? (
            <Group title="Servers">
              <Row label="Receiving server (IMAP)" error={show("imap_server")}><Input autoCapitalize="none" spellCheck={false} placeholder="imap.company.com" {...bind("imap_server")} /></Row>
              <Row label="Receiving port" error={show("imap_port")}><Input inputMode="numeric" className="num w-24" {...bind("imap_port")} /></Row>
              <Row label="Sending server (SMTP)" error={show("smtp_server")}><Input autoCapitalize="none" spellCheck={false} placeholder="smtp.company.com" {...bind("smtp_server")} /></Row>
              <Row label="Sending port" error={show("smtp_port")}><Input inputMode="numeric" className="num w-24" {...bind("smtp_port")} /></Row>
            </Group>
          ) : <p className="last:border-b-0 border-b border-line px-4 py-3 text-sm text-muted">Receives from {form.imap_server} on port {form.imap_port}, sends through {form.smtp_server} on port {form.smtp_port}.</p>}
          {owner && (
            <div className="px-4 py-4">
              {failed && <p role="alert" className="mb-3 flex gap-2.5 rounded bg-over-soft px-3 py-2.5 text-over"><AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />{failed}</p>}
              <div className="flex flex-wrap items-center gap-2">
                <Button type="submit" variant="primary" loading={test.isPending || save.isPending}>{test.isPending ? "Testing the connection" : dirty || !saved.connected ? "Test and save" : "Test the connection"}</Button>
                {failed && <Button onClick={() => save.mutate()}>Save anyway</Button>}
                {dirty && !test.isPending && !save.isPending && <Button variant="ghost" onClick={() => { setForm(start); setProvider(providerOf(start.imap_server)); setTried(false); test.reset(); }}>Discard changes</Button>}
                {test.data?.ok && !dirty && <span role="status" className="flex items-center gap-1.5 text-sm text-clear"><Check className="size-4" aria-hidden />{test.data.message}</span>}
              </div>
            </div>
          )}
        </Panel>
      </fieldset>
    </form>
  );
}
