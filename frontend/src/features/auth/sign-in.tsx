import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Eye, EyeOff } from "lucide-react";
import { NAME } from "@/lib/brand";
import { Logo } from "@/app/shell";
import { call, client, session, type S } from "@/api/client";
import { usePlans } from "@/features/website/plans";
import { RouteMap, type Lane } from "@/map";
import { Button, Field, IconButton, Input, Skeleton } from "@/ui";

export function SignIn() {
  const from = (useLocation().state as { from?: string } | null)?.from ?? "/";
  const navigate = useNavigate();
  const qc = useQueryClient();
  // Read once: signing in below sets the token and does its own redirect.
  const [already] = useState(() => Boolean(session.get()));
  const status = useQuery({ queryKey: ["auth-status"], queryFn: () => call(client.GET("/api/v1/auth/status")), enabled: !already, retry: false });

  useEffect(() => { document.title = `Sign in · ${NAME}`; return () => { document.title = NAME; }; }, []);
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
  const plans = usePlans().data;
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
      <div className="mt-6 space-y-1.5 text-sm text-muted">
        <p><Link to="/forgot" className="link hover:text-ink">Forgot your password?</Link></p>
        {plans?.signup_open && <p>New here? <Link to="/sign-up" className="link text-ink">Start a free trial</Link></p>}
      </div>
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

export function PasswordField({ label, value, onChange, error, hint, autoComplete, inputRef }: { label: string; value: string; onChange: (value: string) => void; error?: string; hint?: string; autoComplete: string; inputRef?: React.Ref<HTMLInputElement> }) {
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

export const Problem = ({ error }: { error: Error | null }) => (
  <div role="alert">
    {error && <p className="mt-4 flex gap-2 rounded bg-over-soft px-3 py-2 text-sm text-over"><AlertCircle className="mt-px size-4 shrink-0" aria-hidden />{error.message}</p>}
  </div>
);

export const PlateSkeleton = () => (
  <div role="status" aria-label="Loading" className="space-y-5">
    <Skeleton className="h-7 w-28" /><Skeleton className="h-11" /><Skeleton className="h-11" /><Skeleton className="h-11" />
  </div>
);

/** What we help with, on the chart: a few well-travelled lanes. */
const LANES: Lane[] = [
  { key: 1, from: "Shanghai", to: "Rotterdam", mode: "sea", progress: 0.62 },
  { key: 2, from: "Mumbai", to: "Jebel Ali", mode: "sea", progress: 0.4 },
  { key: 3, from: "Frankfurt", to: "Dubai", mode: "air", progress: 0.55 },
  { key: 4, from: "Jeddah", to: "Riyadh", mode: "road", progress: 0.5 },
];

export function Container({ children }: { children: ReactNode }) {
  return (
    <main className="relative flex min-h-dvh flex-col bg-ground md:flex-row">
      <div className="relative h-[200px] shrink-0 md:order-last md:h-auto md:flex-1">
        <RouteMap lanes={LANES} className="absolute inset-0" inset={{ top: 60, bottom: 70 }} label="A chart with shipping lanes between Asia, the Gulf and Europe" />
      </div>
      <div className="flex flex-1 flex-col px-5 py-6 md:max-w-[480px] md:px-12 md:py-9">
        <Link to="/" className="w-fit rounded-sm" aria-label={NAME}><Logo className="text-[26px]" /></Link>
        <div className="flex w-full max-w-[400px] flex-1 flex-col justify-start py-8 md:justify-center">{children}</div>
        <p className="text-sm text-muted">Quotes, shipments and email for freight teams.</p>
      </div>
    </main>
  );
}
