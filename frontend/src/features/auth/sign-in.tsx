import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Eye, EyeOff } from "lucide-react";
import { Logo } from "@/app/shell";
import { call, client, session, type S } from "@/api/client";
import { cn } from "@/lib/cn";
import { Button, Field, IconButton, Input, Skeleton } from "@/ui";

export function SignIn() {
  const from = (useLocation().state as { from?: string } | null)?.from ?? "/";
  const navigate = useNavigate();
  const qc = useQueryClient();
  // Read once: signing in below sets the token and does its own redirect.
  const [already] = useState(() => Boolean(session.get()));
  const status = useQuery({ queryKey: ["auth-status"], queryFn: () => call(client.GET("/api/v1/auth/status")), enabled: !already, retry: false });

  useEffect(() => { document.title = "Sign in · FortunePro"; return () => { document.title = "FortunePro"; }; }, []);
  if (already) return <Navigate to={from} replace />;

  const enter = (result: S["SessionOut"]) => {
    qc.clear();
    session.set(result.token);
    navigate(from, { replace: true });
  };

  return (
    <Container>
      {status.isPending ? <PlateSkeleton />
        : status.isError ? (
          <>
            <h1 className="text-2xl">Can't reach the server</h1>
            <p className="mt-2 text-muted">{status.error.message}</p>
            <Button variant="primary" size="lg" className="mt-5 w-full" loading={status.isFetching} onClick={() => void status.refetch()}>Try again</Button>
          </>
        )
        : status.data.needs_setup ? <Setup onDone={enter} /> : <Login onDone={enter} />}
    </Container>
  );
}

function Login({ onDone }: { onDone: (result: S["SessionOut"]) => void }) {
  const [login, setLogin] = useState("");
  const [password, setPassword] = useState("");
  const [missing, setMissing] = useState(false);
  const field = useRef<HTMLInputElement>(null);
  const signIn = useMutation({
    mutationFn: () => call(client.POST("/api/v1/auth/login", { body: { login: login.trim(), password } })),
    onSuccess: onDone,
    onError: () => { field.current?.focus(); field.current?.select(); },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setMissing(!login.trim() || !password);
    if (login.trim() && password) signIn.mutate();
  };
  return (
    <form onSubmit={submit} noValidate>
      <h1 className="text-2xl">Sign in</h1>
      <div className="mt-5 space-y-4">
        <Field label="Email or username" error={missing && !login.trim() ? "Enter your email or username" : undefined}>
          <Input name="username" autoComplete="username" autoCapitalize="none" spellCheck={false} autoFocus className="h-11" value={login} onChange={(e) => setLogin(e.target.value)} />
        </Field>
        <PasswordField inputRef={field} label="Password" autoComplete="current-password" value={password} onChange={setPassword} error={missing && !password ? "Enter your password" : undefined} />
      </div>
      <Problem error={signIn.error} />
      <Button type="submit" variant="primary" size="lg" className="mt-5 w-full" loading={signIn.isPending}>Sign in</Button>
      <p className="mt-4 text-sm text-muted">Forgot your password? An owner or admin of your company can set a new one for you in Settings, Team.</p>
    </form>
  );
}

function Setup({ onDone }: { onDone: (result: S["SessionOut"]) => void }) {
  const [form, setForm] = useState({ company_name: "", name: "", login: "", password: "" });
  const [tried, setTried] = useState(false);
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));
  const errors = {
    company_name: form.company_name.trim() ? undefined : "Enter your company name",
    name: form.name.trim() ? undefined : "Enter your name",
    login: /^\S+@\S+\.\S+$/.test(form.login.trim()) ? undefined : "Enter a full email address",
    password: form.password.length >= 10 ? undefined : "Use at least 10 characters",
  };
  const setup = useMutation({
    mutationFn: () => call(client.POST("/api/v1/auth/setup", { body: { ...form, login: form.login.trim() } })),
    onSuccess: onDone,
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setTried(true);
    if (!Object.values(errors).some(Boolean)) return setup.mutate();
    const form = e.currentTarget as HTMLElement;
    window.setTimeout(() => form.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus(), 0);
  };
  const show = (key: keyof typeof errors) => (tried ? errors[key] : undefined);
  return (
    <form onSubmit={submit} noValidate>
      <h1 className="text-2xl">Set up your workspace</h1>
      <p className="mt-1 text-muted">You will be the owner. Add your team and mailbox next.</p>
      <div className="mt-5 space-y-4">
        <Field label="Company name" error={show("company_name")}><Input autoFocus autoComplete="organization" className="h-11" value={form.company_name} onChange={(e) => set({ company_name: e.target.value })} /></Field>
        <Field label="Your name" error={show("name")} hint="Signs the emails you send"><Input autoComplete="name" className="h-11" value={form.name} onChange={(e) => set({ name: e.target.value })} /></Field>
        <Field label="Email" error={show("login")}><Input type="email" autoComplete="username" className="h-11" value={form.login} onChange={(e) => set({ login: e.target.value })} /></Field>
        <PasswordField label="Password" autoComplete="new-password" hint="At least 10 characters" value={form.password} onChange={(password) => set({ password })} error={show("password")} />
      </div>
      <Problem error={setup.error} />
      <Button type="submit" variant="primary" size="lg" className="mt-5 w-full" loading={setup.isPending}>Create workspace</Button>
    </form>
  );
}

function PasswordField({ label, value, onChange, error, hint, autoComplete, inputRef }: { label: string; value: string; onChange: (value: string) => void; error?: string; hint?: string; autoComplete: string; inputRef?: React.Ref<HTMLInputElement> }) {
  const [shown, setShown] = useState(false);
  return (
    <div className="relative">
      <Field label={label} error={error} hint={hint}>
        <Input ref={inputRef} type={shown ? "text" : "password"} autoComplete={autoComplete} className="h-11 pr-11" value={value} onChange={(e) => onChange(e.target.value)} />
      </Field>
      <IconButton label={shown ? "Hide password" : "Show password"} aria-pressed={shown} className="absolute right-1 top-[28px] text-muted" onClick={() => setShown((v) => !v)}>{shown ? <EyeOff /> : <Eye />}</IconButton>
    </div>
  );
}

const Problem = ({ error }: { error: Error | null }) => (
  <div role="alert">
    {error && <p className="mt-4 flex gap-2 rounded bg-over-soft px-3 py-2 text-sm text-over"><AlertCircle className="mt-px size-4 shrink-0" aria-hidden />{error.message}</p>}
  </div>
);

const PlateSkeleton = () => (
  <div role="status" aria-label="Loading" className="space-y-5">
    <Skeleton className="h-7 w-28" /><Skeleton className="h-11" /><Skeleton className="h-11" /><Skeleton className="h-11" />
  </div>
);

/** The door end of a container. The form is the plate riveted to it. */
function Container({ children }: { children: ReactNode }) {
  return (
    <main className="corrugated relative flex min-h-dvh flex-col overflow-hidden">
      <LockRod className="left-[7%]" /><LockRod className="left-[19%]" /><LockRod flip className="right-[19%]" /><LockRod flip className="right-[7%]" />
      <header className="relative flex items-start justify-between gap-4 p-5 md:p-8">
        <Logo className="text-[28px] [&>span]:h-9 [&>span]:px-1.5" />
        <Marking />
      </header>
      <div className="relative flex flex-1 items-start justify-center px-4 pb-10 pt-2 sm:items-center sm:pb-24">
        <div className="relative w-full max-w-[400px] rounded-md bg-panel p-6 text-ink shadow-pop sm:p-8">
          {["left-2 top-2", "right-2 top-2", "bottom-2 left-2", "bottom-2 right-2"].map((at) => <span key={at} aria-hidden className={cn("absolute size-1.5 rounded-full bg-edge/50", at)} />)}
          {children}
        </div>
      </div>
    </main>
  );
}

/** The number painted on every box, with its check digit in a frame. */
function Marking() {
  return (
    <div aria-hidden className="select-none text-right font-head font-semibold leading-none text-hull-ink/85">
      <p className="flex items-center justify-end gap-2 text-[26px] md:text-[40px]">FPRU 204518<span className="grid h-[1.15em] place-items-center border-2 border-current px-[0.2em]">2</span></p>
      <p className="mt-1.5 text-lg text-hull-muted md:text-[26px]">45G1</p>
    </div>
  );
}

function LockRod({ className, flip }: { className: string; flip?: boolean }) {
  return (
    <div aria-hidden className={cn("absolute inset-y-0 hidden w-2.5 border-x border-hull-deep bg-hull-ink/[0.09] lg:block", className)}>
      {["top-[12%]", "top-[46%]", "bottom-[10%]"].map((at) => <span key={at} className={cn("absolute -left-2 h-7 w-[26px] rounded-sm border border-hull-deep bg-hull", at)} />)}
      <span className={cn("absolute top-[60%] h-2.5 w-24 border border-hull-deep bg-hull-ink/15", flip ? "right-0 rounded-l-sm" : "left-0 rounded-r-sm")} />
    </div>
  );
}
