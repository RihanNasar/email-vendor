import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MailCheck } from "lucide-react";
import { NAME } from "@/lib/brand";
import { call, client, session, type S } from "@/api/client";
import { usePlans } from "@/features/website/plans";
import { Button, buttonClass, Field, Input } from "@/ui";
import { Container, PasswordField, PlateSkeleton, Problem } from "./sign-in";

export const focusFirstError = (form: HTMLElement) => window.setTimeout(() => form.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus(), 0);
export const isEmail = (text: string) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(text.trim());

/** The link that would have been mailed. Only ever there on a developer's machine. */
export const DevLink = ({ link }: { link: string | null }) => link && <p className="mt-6 rounded-md bg-flag-soft px-4 py-3 text-sm text-flag-text">Test mode, so no email was sent. <a href={link} className="underline underline-offset-2">Open the link</a></p>;

export function SignUp() {
  const [params] = useSearchParams();
  const plans = usePlans();
  const [form, setForm] = useState({ company: "", name: "", email: "" });
  const [tried, setTried] = useState(false);
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));
  useEffect(() => { document.title = `Start a free trial · ${NAME}`; return () => { document.title = NAME; }; }, []);
  const errors = {
    company: form.company.trim() ? undefined : "Enter your company name",
    name: form.name.trim() ? undefined : "Enter your name",
    email: isEmail(form.email) ? undefined : "Enter a full email address",
  };
  const plan: S["SignupIn"]["plan"] = params.get("plan") === "starter" ? "starter" : params.get("plan") === "fleet" ? "fleet" : "team";
  const send = useMutation({ mutationFn: () => call(client.POST("/api/v1/public/signup", { body: { company: form.company.trim(), name: form.name.trim(), email: form.email.trim(), plan, interval: params.get("pay") === "year" ? "year" : "month" } })) });
  const submit = (e: FormEvent) => { e.preventDefault(); setTried(true); if (!Object.values(errors).some(Boolean)) send.mutate(); else focusFirstError(e.currentTarget as HTMLElement); };
  const show = (key: keyof typeof errors) => (tried ? errors[key] : undefined);

  if (send.data) return (
    <Container>
      <MailCheck className="size-8 stroke-[1.4]" aria-hidden />
      <h1 className="mt-4 text-2xl" role="status">Check your mail</h1>
      <p className="mt-2 text-muted">We sent a link to <span className="break-all text-ink">{form.email.trim()}</span>. Open it within a day to choose a password and start.</p>
      <p className="mt-4 text-sm text-muted">Nothing there? Look in spam, or <button type="button" className="link hover:text-ink" onClick={() => send.reset()}>try again</button>.</p>
      <DevLink link={send.data.dev_link} />
    </Container>
  );
  return (
    <Container>
      {plans.isPending ? <PlateSkeleton /> : plans.data && !plans.data.signup_open ? (
        <>
          <h1 className="text-2xl">Sign-up is not open here</h1>
          <p className="mt-2 text-muted">Accounts are set up by the team that runs this.{plans.data.contact_email && <> Write to <a className="link text-ink" href={`mailto:${plans.data.contact_email}`}>{plans.data.contact_email}</a>.</>}</p>
          <Link to="/sign-in" className={buttonClass("secondary", "lg", "mt-6")}>Sign in</Link>
        </>
      ) : (
        <form onSubmit={submit} noValidate>
          <h1 className="text-2xl">Try it free for {plans.data?.trial_days ?? 14} days</h1>
          <p className="mt-1.5 text-muted">Everything included. No card.</p>
          <div className="mt-6 space-y-4">
            <Field label="Company" error={show("company")}><Input autoFocus autoComplete="organization" className="h-11" value={form.company} onChange={(e) => set({ company: e.target.value })} /></Field>
            <Field label="Your name" error={show("name")}><Input autoComplete="name" className="h-11" value={form.name} onChange={(e) => set({ name: e.target.value })} /></Field>
            <Field label="Work email" error={show("email")}><Input type="email" autoComplete="email" className="h-11" value={form.email} onChange={(e) => set({ email: e.target.value })} /></Field>
          </div>
          <Problem error={send.error} />
          <Button type="submit" variant="primary" size="lg" className="mt-6 w-full" loading={send.isPending}>Send me the link</Button>
          <p className="mt-5 text-sm text-muted">Have an account? <Link to="/sign-in" className="link text-ink">Sign in</Link></p>
        </form>
      )}
    </Container>
  );
}

/** Where the link in the mail leads. The token stays behind the #, so it is in no server log. */
export function Welcome() {
  const [token] = useState(() => window.location.hash.slice(1));
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [password, setPassword] = useState("");
  const [tried, setTried] = useState(false);
  const who = useQuery({ queryKey: ["signup", token], queryFn: () => call(client.POST("/api/v1/public/signup/look", { body: { token } })), retry: false, staleTime: Infinity });
  const start = useMutation({
    mutationFn: () => call(client.POST("/api/v1/public/signup/confirm", { body: { token, password } })),
    onSuccess: (r) => { qc.clear(); session.clear(); session.set(r.token); localStorage.setItem("fp-pay-by", r.interval); navigate("/", { replace: true }); },
  });
  const wrong = password.length >= 10 ? undefined : "Use at least 10 characters";
  return (
    <Container>
      {who.isPending ? <PlateSkeleton /> : who.isError ? (
        <><h1 className="text-2xl">This link does not work</h1><p className="mt-2 text-muted">{who.error.message}</p><Link to="/sign-up" className={buttonClass("primary", "lg", "mt-6")}>Start again</Link></>
      ) : (
        <form noValidate onSubmit={(e) => { e.preventDefault(); setTried(true); if (!wrong) start.mutate(); }}>
          <h1 className="text-2xl">Welcome, {who.data.name.split(" ")[0]}</h1>
          <p className="mt-1.5 text-muted">Choose a password for {who.data.company}.</p>
          <div className="mt-6 space-y-4">
            <Field label="Email"><Input readOnly autoComplete="username" className="h-11 text-muted" value={who.data.email} /></Field>
            <PasswordField label="Password" autoComplete="new-password" hint="At least 10 characters" value={password} onChange={setPassword} error={tried ? wrong : undefined} />
          </div>
          <Problem error={start.error} />
          <Button type="submit" variant="primary" size="lg" className="mt-6 w-full" loading={start.isPending}>Start</Button>
        </form>
      )}
    </Container>
  );
}
