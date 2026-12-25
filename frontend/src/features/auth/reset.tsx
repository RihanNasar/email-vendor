import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { call, client, session } from "@/api/client";
import { Button, buttonClass, Field, Input } from "@/ui";
import { Container, PasswordField, Problem } from "./sign-in";
import { DevLink, isEmail } from "./sign-up";

export function Forgot() {
  const [email, setEmail] = useState("");
  const [tried, setTried] = useState(false);
  const send = useMutation({ mutationFn: () => call(client.POST("/api/v1/public/password/forgot", { body: { email: email.trim() } })) });
  if (send.data) return (
    <Container>
      <h1 className="text-2xl" role="status">Check your mail</h1>
      <p className="mt-2 text-muted">If <span className="break-all text-ink">{email.trim()}</span> has an account, a link to choose a new password is on its way. It works for two hours.</p>
      <DevLink link={send.data.dev_link} />
      <Link to="/sign-in" className={buttonClass("secondary", "lg", "mt-6 w-fit")}>Back to sign in</Link>
    </Container>
  );
  return (
    <Container>
      <form noValidate onSubmit={(e) => { e.preventDefault(); setTried(true); if (isEmail(email)) send.mutate(); }}>
        <h1 className="text-2xl">Choose a new password</h1>
        <p className="mt-1.5 text-muted">We send a link to your email address.</p>
        <Field label="Email" className="mt-6" error={tried && !isEmail(email) ? "Enter a full email address" : undefined}><Input type="email" autoFocus autoComplete="username" className="h-11" value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
        <Problem error={send.error} />
        <Button type="submit" variant="primary" size="lg" className="mt-6 w-full" loading={send.isPending}>Send the link</Button>
        <p className="mt-5 text-sm text-muted">No email address on your login? An owner or admin of your company can set a new password under Settings, Team. <Link to="/sign-in" className="link hover:text-ink">Back</Link></p>
      </form>
    </Container>
  );
}

export function Reset() {
  const [token] = useState(() => window.location.hash.slice(1));
  const [password, setPassword] = useState("");
  const [tried, setTried] = useState(false);
  const wrong = password.length >= 10 ? undefined : "Use at least 10 characters";
  const save = useMutation({ mutationFn: () => call(client.POST("/api/v1/public/password/reset", { body: { token, password } })), onSuccess: () => session.clear() });
  return (
    <Container>
      {save.data ? (
        <><h1 className="text-2xl" role="status">Your password is changed</h1><p className="mt-2 text-muted">You were signed out everywhere else.</p><Link to="/sign-in" className={buttonClass("primary", "lg", "mt-6 w-fit")}>Sign in</Link></>
      ) : (
        <form noValidate onSubmit={(e) => { e.preventDefault(); setTried(true); if (!wrong) save.mutate(); }}>
          <h1 className="mb-6 text-2xl">Choose a new password</h1>
          <PasswordField label="New password" autoComplete="new-password" hint="At least 10 characters" value={password} onChange={setPassword} error={tried ? wrong : undefined} />
          <Problem error={save.error} />
          {save.isError && <Link to="/forgot" className="link mt-3 inline-block text-sm">Ask for a new link</Link>}
          <Button type="submit" variant="primary" size="lg" className="mt-6 w-full" loading={save.isPending}>Save password</Button>
        </form>
      )}
    </Container>
  );
}
