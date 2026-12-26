/** Connecting a mailbox at Microsoft: a person signs in there, and comes back to /connect/microsoft. */
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { AlertCircle, Check, Loader2 } from "lucide-react";
import { useMutation } from "@tanstack/react-query";
import { call, client, session, type S } from "@/api/client";
import { useAction, useCan, useMe } from "@/api/hooks";
import { Container } from "@/features/auth/sign-in";
import { Button, buttonClass, Checkbox, CopyButton, Fold, Input } from "@/ui";
import { Group, Row } from "./parts";

export function MicrosoftSignIn({ saved }: { saved: S["MailboxOut"] }) {
  const owner = useCan("manage"), platform = useMe().data?.platform_admin;
  const now = saved.provider === "microsoft" && saved.connected;
  const wasShared = now && saved.signed_in_as !== saved.email_address;
  const [shared, setShared] = useState(wasShared);
  const [address, setAddress] = useState(wasShared ? saved.email_address : "");
  const [tried, setTried] = useState(false);
  const wrong = !shared || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(address.trim()) ? undefined : "Enter the full email address";
  const ask = () => call(client.POST("/api/v1/settings/mailbox/microsoft/start", { body: { shared_address: shared ? address.trim() : null } }));
  const start = useAction({ run: ask, onDone: (to) => window.location.assign(to.url) });
  const approval = useAction({ run: ask });
  if (!saved.microsoft_available) return (
    <Group title="Not switched on yet">
      <p className="mt-1 max-w-prose text-muted">{platform
        ? <>This server needs an app registration at Microsoft first. It takes ten minutes, once for all your clients: register an app at <a className="link hover:no-underline" href="https://entra.microsoft.com" target="_blank" rel="noreferrer">entra.microsoft.com</a>, then set MICROSOFT_CLIENT_ID and MICROSOFT_CLIENT_SECRET. The steps are in docs/CONNECTING.md.</>
        : "Whoever runs this server has to switch on signing in with Microsoft. Ask them, it takes ten minutes."}</p>
    </Group>
  );
  const submit = (e: FormEvent) => { e.preventDefault(); setTried(true); if (!wrong) start.mutate(); };
  return (
    <form noValidate onSubmit={submit}>
      <Group title={now ? "Signed in" : "Sign-in"} intro={now ? `As ${saved.signed_in_as}. Sign in again to use another account, or when Microsoft asks for it.` : "You sign in at Microsoft. Your password never comes here."}>
        <label className="mt-3 flex min-h-9 items-center gap-2.5"><Checkbox checked={shared} disabled={!owner} onCheckedChange={(v) => setShared(v === true)} />Read an address that several people share</label>
        {shared && <Row label="Shared address" hint="Sign in as someone who may open it and send as it" error={tried ? wrong : undefined}><Input type="email" autoComplete="off" placeholder="quotes@company.com" value={address} onChange={(e) => setAddress(e.target.value)} /></Row>}
      </Group>
      {owner && (
        <div className="py-4">
          <Button type="submit" variant="primary" loading={start.isPending || start.isSuccess}>{now ? "Sign in again" : "Sign in with Microsoft"}</Button>
          <div className="mt-5"><Fold title="Microsoft says my IT team has to approve this">
            <p className="max-w-prose text-muted">Send them a link. When an administrator has opened it and accepted, come back and sign in.</p>
            <div className="mt-3">{approval.data ? <CopyButton text={approval.data.approval_url}>Copy the link for IT</CopyButton> : <Button onClick={() => { setTried(true); if (!wrong) approval.mutate(); }} loading={approval.isPending}>Make the link</Button>}</div>
          </Fold></div>
        </div>
      )}
    </form>
  );
}

const REASON: Record<string, string> = {
  access_denied: "You did not accept, or your company does not let you. If Microsoft asked for an administrator, go back and make a link for your IT team.",
  consent_required: "Your IT team has to approve this first. Go back and make a link for them.",
};

/** Where Microsoft sends people back to. It has the answer in the address, which is taken out at once. */
export function MicrosoftReturn() {
  const [params] = useSearchParams(), navigate = useNavigate();
  const [said] = useState(() => ({ code: params.get("code"), state: params.get("state"), error: params.get("error"), approved: params.get("admin_consent")?.toLowerCase() === "true" }));
  const finish = useMutation({ mutationFn: (body: S["MicrosoftFinishIn"]) => call(client.POST("/api/v1/settings/mailbox/microsoft/finish", { body })), onSuccess: () => navigate("/settings/mailbox", { replace: true }) });
  const begun = useRef(false), send = finish.mutate, signedIn = Boolean(session.get());
  useEffect(() => {
    if (begun.current) return;
    begun.current = true;
    window.history.replaceState(null, "", "/connect/microsoft");
    if (said.code && said.state && signedIn) send({ code: said.code, state: said.state });
  }, [said, signedIn, send]);
  const back = (text: string) => <Link to="/settings/mailbox" className={buttonClass("primary", "lg", "mt-6 w-fit")}>{text}</Link>;
  if (said.approved && !said.error) return <Container><h1 className="flex items-center gap-2 text-2xl" role="status"><Check className="size-6 text-clear" aria-hidden />Approved</h1><p className="mt-2 text-muted">People in your company can now connect their mailbox. Tell whoever asked you, they can sign in.</p></Container>;
  const problem = finish.error?.message ?? (said.error ? (REASON[said.error] ?? "Microsoft did not let you in. Try again.") : !signedIn ? "You are not signed in here any more. Sign in, then connect the mailbox again." : !said.code ? "There is nothing to finish here. Start under Settings, Mailbox." : null);
  return (
    <Container>
      {problem
        ? <><h1 className="flex items-center gap-2 text-2xl"><AlertCircle className="size-6 text-over" aria-hidden />The mailbox is not connected</h1><p role="alert" className="mt-2 text-muted">{problem}</p>{back(signedIn ? "Back to the mailbox" : "Sign in")}</>
        : <p role="status" className="flex items-center gap-2.5 text-lg"><Loader2 className="size-5 animate-spin" aria-hidden />Connecting your mailbox</p>}
    </Container>
  );
}
