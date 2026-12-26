import { useState, type FormEvent } from "react";
import { call, client, type S } from "@/api/client";
import { keys, useAction } from "@/api/hooks";
import { Existing, HandOver, PasswordField } from "@/features/settings/team";
import { temporaryPassword } from "@/features/settings/parts";
import { Button, Dialog, Field, Input, Select, Textarea } from "@/ui";

const budget = (text: string) => (text.trim() === "" ? null : Number(text));
const badBudget = (text: string) => { const n = budget(text); return n != null && !(n >= 0 && n <= 100_000) ? "Enter an amount, or leave it empty" : undefined; };
const BUDGET_HINT = "At this amount the AI pauses until next month and everything carries on without it. Empty means no limit.";

export function AddClient({ onClose }: { onClose: () => void }) {
  const [form, setForm] = useState(() => ({ name: "", owner_name: "", owner_login: "", owner_password: temporaryPassword(), ai: "" }));
  const [tried, setTried] = useState(false);
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));
  const add = useAction({
    run: () => call(client.POST("/api/v1/platform/workspaces", { body: { name: form.name.trim(), owner_name: form.owner_name.trim(), owner_login: form.owner_login.trim(), owner_password: form.owner_password, ai_budget_usd: budget(form.ai) } })),
    refresh: [keys.clients],
  });
  const errors = {
    name: form.name.trim() ? undefined : "Enter the company name",
    owner_name: form.owner_name.trim() ? undefined : "Enter their name",
    owner_login: /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.owner_login.trim()) ? undefined : "Enter a full email address",
    owner_password: form.owner_password.length >= 10 ? undefined : "Use at least 10 characters",
    ai: badBudget(form.ai),
  };
  const show = (key: keyof typeof errors) => (tried ? errors[key] : undefined);
  const submit = (e: FormEvent) => { e.preventDefault(); setTried(true); if (!Object.values(errors).some(Boolean)) add.mutate(); };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} size="sm" title={add.data ? `${add.data.name} is ready` : "Add a client"}
      footer={!add.data && <><Button variant="ghost" onClick={onClose}>Cancel</Button><Button type="submit" form="add-client" variant="primary" loading={add.isPending}>Add client</Button></>}>
      {add.data ? (add.data.owner_existing_login ? <Existing name={form.owner_name.trim()} onClose={onClose} /> : <HandOver name={form.owner_name.trim()} login={form.owner_login.trim()} password={form.owner_password} onClose={onClose} />) : (
        <form id="add-client" noValidate onSubmit={submit} className="space-y-4">
          <Field label="Company" error={show("name")}><Input autoFocus autoComplete="off" value={form.name} onChange={(e) => set({ name: e.target.value })} /></Field>
          <Field label="Owner's name" error={show("owner_name")}><Input autoComplete="off" value={form.owner_name} onChange={(e) => set({ owner_name: e.target.value })} /></Field>
          <Field label="Owner's email" error={show("owner_login")}><Input type="email" autoComplete="off" value={form.owner_login} onChange={(e) => set({ owner_login: e.target.value })} /></Field>
          <PasswordField value={form.owner_password} onChange={(owner_password) => set({ owner_password })} error={show("owner_password")} />
          <Field label="AI budget per month, USD" hint={BUDGET_HINT} error={show("ai")}><Input className="num w-32" inputMode="decimal" value={form.ai} onChange={(e) => set({ ai: e.target.value })} /></Field>
        </form>
      )}
    </Dialog>
  );
}

export function EditClient({ item, onClose }: { item: S["WorkspaceOut"]; onClose: () => void }) {
  const [form, setForm] = useState({ name: item.name, ai: item.ai_budget_usd == null ? "" : String(item.ai_budget_usd), note: item.note ?? "", plan: item.plan });
  const byCard = item.plan === "starter" || item.plan === "team" || item.plan === "fleet";
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));
  const save = useAction({
    run: () => call(client.PATCH("/api/v1/platform/workspaces/{workspace_id}", { params: { path: { workspace_id: item.id } }, body: { name: form.name.trim(), ai_budget_usd: budget(form.ai), note: form.note.trim() || null, ...(!byCard && form.plan !== item.plan ? { plan: form.plan as "managed" | "trial" } : {}) } })),
    refresh: [keys.clients], success: "Saved", onDone: onClose,
  });
  const wrong = badBudget(form.ai);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} size="sm" title={item.name}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button type="submit" form="edit-client" variant="primary" disabled={!form.name.trim() || Boolean(wrong)} loading={save.isPending}>Save</Button></>}>
      <form id="edit-client" noValidate onSubmit={(e) => { e.preventDefault(); if (form.name.trim() && !wrong) save.mutate(); }} className="space-y-4">
        <Field label="Company"><Input value={form.name} onChange={(e) => set({ name: e.target.value })} /></Field>
        <Field label="AI budget per month, USD" hint={BUDGET_HINT} error={wrong}><Input className="num w-32" inputMode="decimal" value={form.ai} onChange={(e) => set({ ai: e.target.value })} /></Field>
        {byCard
          ? <p className="text-sm text-muted">They pay by card, so their plan follows their subscription.</p>
          : <Field label="Plan" hint="Managed has no limits: you charge them yourself. A trial starts today."><Select value={form.plan} onChange={(e) => set({ plan: e.target.value as typeof form.plan })}><option value="managed">Managed by us</option><option value="trial">Free trial</option></Select></Field>}
        <Field label="Notes for your team" hint="The client never sees this"><Textarea rows={3} value={form.note} onChange={(e) => set({ note: e.target.value })} /></Field>
      </form>
    </Dialog>
  );
}
