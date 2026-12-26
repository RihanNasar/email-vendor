import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, LogOut } from "lucide-react";
import { NAME } from "@/lib/brand";
import { signOut } from "@/app/shell";
import { ApiError, call, client, session, type S } from "@/api/client";
import { keys, useAction, useMe, useRoles } from "@/api/hooks";
import { setShortcuts, shortcutsOn } from "@/lib/shortcuts";
import { setTheme, useTheme, type Theme } from "@/lib/theme";
import { Button, Field, Input, Panel, Segmented, SkeletonRows, Switch } from "@/ui";
import { Section } from "./parts";

export function AccountSettings() {
  const user = useMe().data?.user;
  const role = useRoles().data?.find((r) => r.key === user?.role)?.label;
  const theme = useTheme();
  const [shortcuts, setOn] = useState(shortcutsOn);
  if (!user) return <Section title="My account"><Panel flush><SkeletonRows rows={4} /></Panel></Section>;
  return (
    <Section title="My account" intro={`${user.name}, ${user.login}${role ? `. ${role}.` : ""}`} actions={<Button icon={<LogOut className="size-4" />} onClick={signOut}>Sign out</Button>}>
      {user.must_change_password && (
        <p role="alert" className="mb-4 flex items-start gap-2.5 rounded bg-flag px-4 py-3 font-medium text-flag-ink"><AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />You signed in with a temporary password. Choose your own to start using {NAME}.</p>
      )}
      <div className="space-y-4">
        <Panel title={user.must_change_password ? "Choose your password" : "Change password"}><PasswordForm login={user.login} required={user.must_change_password} /></Panel>
        {!user.must_change_password && (
          <Panel title="This device" flush>
            <div className="divide-y divide-line">
              <div className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div><p className="font-medium">Appearance</p><p className="text-sm text-muted">Dark is easier on the eyes at night</p></div>
                <Segmented<Theme> label="Appearance" value={theme} onChange={setTheme} options={[{ value: "system", label: "Match device" }, { value: "light", label: "Light" }, { value: "dark", label: "Dark" }]} />
              </div>
              <div className="flex items-center justify-between gap-6 py-3">
                <div><label htmlFor="single-keys" className="font-medium">Single-key shortcuts</label><p className="text-sm text-muted">Press ? anywhere to see them. Switch them off if you use speech input or press keys by accident.</p></div>
                <Switch id="single-keys" checked={shortcuts} onCheckedChange={(on) => { setShortcuts(on); setOn(on); }} />
              </div>
            </div>
          </Panel>
        )}
      </div>
    </Section>
  );
}

function PasswordForm({ login, required }: { login: string; required: boolean }) {
  const blank = { current: "", next: "", again: "" };
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [form, setForm] = useState(blank);
  const [tried, setTried] = useState(false);
  const change = useAction({
    run: async () => {
      const result = await call(client.POST("/api/v1/auth/password", { body: { current_password: form.current, new_password: form.next } }));
      // The old session died with the old password. Everything after this needs the new one.
      session.set(result.token);
      return result;
    },
    success: required ? "Password saved" : "Password changed. Your other devices were signed out.",
    onDone: (result) => {
      // The shell sends people back here for as long as it thinks the password is temporary.
      qc.setQueryData<S["MeOut"]>(keys.me, (me) => me && { ...me, user: result.user });
      setForm(blank);
      setTried(false);
      if (required) navigate("/", { replace: true });
    },
  });
  const wrong = change.error instanceof ApiError && change.error.status === 400 && /current/.test(change.error.message) ? change.error.message : undefined;
  const errors = {
    current: form.current ? wrong : `Enter ${required ? "the temporary" : "your current"} password`,
    next: form.next.length < 10 ? "Use at least 10 characters" : form.next === form.current ? "Choose a different one from the current password" : undefined,
    again: form.again === form.next ? undefined : "The two new passwords are not the same",
  };
  const set = (patch: Partial<typeof form>) => { if (change.error) change.reset(); setForm((f) => ({ ...f, ...patch })); };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    setTried(true);
    if (form.current && !errors.next && !errors.again) change.mutate();
  };
  const show = (key: keyof typeof errors) => (tried ? errors[key] : undefined);
  return (
    <form noValidate onSubmit={submit} className="max-w-sm space-y-4">
      <input type="text" name="username" autoComplete="username" value={login} readOnly hidden />
      <Field label={required ? "Temporary password" : "Current password"} error={show("current")}><Input type="password" autoComplete="current-password" value={form.current} onChange={(e) => set({ current: e.target.value })} /></Field>
      <Field label="New password" hint="At least 10 characters" error={show("next")}><Input type="password" autoComplete="new-password" value={form.next} onChange={(e) => set({ next: e.target.value })} /></Field>
      <Field label="New password again" error={show("again")}><Input type="password" autoComplete="new-password" value={form.again} onChange={(e) => set({ again: e.target.value })} /></Field>
      <Button type="submit" variant={required ? "primary" : "secondary"} loading={change.isPending}>{required ? "Save and continue" : "Change password"}</Button>
    </form>
  );
}
