import { useState, type FormEvent } from "react";
import { KeyRound, MoreHorizontal, Plus, Power, RefreshCw } from "lucide-react";
import { ApiError, call, client, type S } from "@/api/client";
import { keys, useAction, useCan, useMe, useRoles, useTeam } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { fmtAgo } from "@/lib/format";
import { Avatar, Button, Confirm, CopyButton, Dialog, ErrorState, Field, IconButton, Input, Menu, MenuItem, Panel, Select, SkeletonRows, Tag } from "@/ui";
import { Locked, OWNER_ONLY, Section, temporaryPassword } from "./parts";

type User = S["UserOut"];
type Role = User["role"];

/** Only an owner may hand out or take away ownership. */
function RoleOptions() {
  const mine = useMe().data?.user.role;
  return (useRoles().data ?? []).filter((r) => r.key !== "owner" || mine === "owner").map((r) => <option key={r.key} value={r.key}>{r.label}</option>);
}

export function TeamSettings() {
  const owner = useCan("manage");
  const roles = useRoles().data ?? [];
  const team = useTeam();
  const [adding, setAdding] = useState(false);
  return (
    <Section title="Team" intro="Everyone signs in as themselves, so the history shows who did what." actions={owner && <Button variant="primary" icon={<Plus className="size-4" />} onClick={() => setAdding(true)}>Add someone</Button>}>
      {!owner && <Locked>{OWNER_ONLY}</Locked>}
      <Panel flush>
        {team.isPending ? <SkeletonRows rows={3} /> : team.isError ? <ErrorState error={team.error} retry={() => void team.refetch()} />
          : <ul className="divide-y divide-line">{team.data.map((u) => <Member key={u.id} user={u} owner={owner} />)}</ul>}
      </Panel>
      <h3 className="mt-6 text-lg">What each role can do</h3>
      <dl className="mt-1 divide-y divide-line">
        {roles.map((r) => <div key={r.key} className="flex gap-4 py-2"><dt className="w-28 shrink-0 font-medium">{r.label}</dt><dd className="text-muted">{r.description}</dd></div>)}
      </dl>
      {adding && <AddMember onClose={() => setAdding(false)} />}
    </Section>
  );
}

function Member({ user: u, owner: manage }: { user: User; owner: boolean }) {
  const me = useMe().data?.user;
  const label = (role: Role) => roles?.find((r) => r.key === role)?.label ?? role;
  const roles = useRoles().data;
  const owner = manage && (u.role !== "owner" || me?.role === "owner");
  const [open, setOpen] = useState<"reset" | "deactivate" | null>(null);
  const patch = useAction({
    run: (body: S["UserPatch"]) => call(client.PATCH("/api/v1/team/{user_id}", { params: { path: { user_id: u.id } }, body })),
    refresh: [keys.team],
    success: (_, body) => (body.role ? `${u.name}'s role is now ${label(body.role)}` : body.active ? `${u.name} can sign in again` : `${u.name} can no longer sign in`),
    onDone: () => setOpen(null),
  });
  const self = me?.id === u.id;
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3">
      <span className={cn("flex min-w-0 flex-1 basis-52 items-center gap-3", !u.active && "opacity-60")}>
        <Avatar name={u.name} size={32} />
        <span className="min-w-0">
          <span className="block truncate font-medium">{u.name}{self && <span className="font-normal text-muted"> (you)</span>}</span>
          <span className="block truncate text-sm text-muted">{u.login}</span>
        </span>
      </span>
      <span className="text-sm text-muted sm:w-36">{!u.active ? <Tag tone="over">Deactivated</Tag> : u.must_change_password ? "Has a temporary password" : u.last_seen_at ? `Seen ${fmtAgo(u.last_seen_at)}` : "Never signed in"}</span>
      <span className="ml-auto flex items-center gap-1 sm:w-[172px]">
        {owner && !self && u.active ? <Select className="w-32" aria-label={`Role for ${u.name}`} value={u.role} disabled={patch.isPending} onChange={(e) => patch.mutate({ role: e.target.value as Role })}><RoleOptions /></Select> : <span className="px-2.5 sm:w-32">{label(u.role)}</span>}
        {owner && !self && (
          <Menu trigger={<IconButton label={`More for ${u.name}`}><MoreHorizontal /></IconButton>}>
            <MenuItem icon={<KeyRound />} disabled={!u.active} onSelect={() => setOpen("reset")}>Reset password</MenuItem>
            {u.active ? <MenuItem icon={<Power />} danger onSelect={() => setOpen("deactivate")}>Deactivate</MenuItem> : <MenuItem icon={<Power />} onSelect={() => patch.mutate({ active: true })}>Let them sign in again</MenuItem>}
          </Menu>
        )}
      </span>
      <Confirm open={open === "deactivate"} onOpenChange={(o) => !o && setOpen(null)} title={`Deactivate ${u.name}?`} action="Deactivate" pending={patch.isPending} onConfirm={() => patch.mutate({ active: false })}>
        They are signed out everywhere at once and cannot sign in. Their work and history stay, and you can let them back in later.
      </Confirm>
      {open === "reset" && <ResetPassword user={u} onClose={() => setOpen(null)} />}
    </li>
  );
}

export function PasswordField({ value, onChange, error }: { value: string; onChange: (value: string) => void; error?: string }) {
  return (
    <div className="flex items-start gap-2">
      <Field className="flex-1" label="Temporary password" error={error} hint="They must choose their own the first time they sign in"><Input className="font-ref" autoComplete="off" spellCheck={false} value={value} onChange={(e) => onChange(e.target.value)} /></Field>
      <IconButton label="Make another password" className="mt-6" onClick={() => onChange(temporaryPassword())}><RefreshCw /></IconButton>
    </div>
  );
}

/** Shown once, because the password cannot be read again afterwards. */
export function HandOver({ name, login, password, onClose }: { name: string; login: string; password: string; onClose: () => void }) {
  return (
    <div className="space-y-4">
      <p>Give {name} these details yourself. We do not email them, and the password is not shown again.</p>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 rounded border border-line bg-sunken px-4 py-3 [&_dt]:text-muted">
        <dt>Address</dt><dd className="break-all">{window.location.origin}</dd>
        <dt>Email</dt><dd className="break-all">{login}</dd>
        <dt>Password</dt><dd className="font-ref">{password}</dd>
      </dl>
      <div className="flex items-center justify-end gap-2">
        <CopyButton text={`${window.location.origin}\nEmail: ${login}\nTemporary password: ${password}`}>Copy all</CopyButton>
        <Button variant="primary" onClick={onClose}>Done</Button>
      </div>
    </div>
  );
}

export function Existing({ name, onClose }: { name: string; onClose: () => void }) {
  return (
    <div className="space-y-4">
      <p>{name} already has a login here for another company, so they keep the password they have. This company now shows in the menu under their name, where they can switch.</p>
      <div className="flex justify-end"><Button variant="primary" onClick={onClose}>Done</Button></div>
    </div>
  );
}

function ResetPassword({ user, onClose }: { user: User; onClose: () => void }) {
  const [password, setPassword] = useState(temporaryPassword);
  const reset = useAction({ run: () => call(client.PATCH("/api/v1/team/{user_id}", { params: { path: { user_id: user.id } }, body: { new_password: password } })), refresh: [keys.team] });
  const short = password.length < 10;
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} size="sm" title={reset.isSuccess ? "New password set" : `Reset ${user.name}'s password`}
      footer={!reset.isSuccess && <><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" disabled={short} loading={reset.isPending} onClick={() => reset.mutate()}>Set password</Button></>}>
      {reset.isSuccess ? <HandOver name={user.name} login={user.login} password={password} onClose={onClose} /> : <div className="space-y-4"><p>This signs them out everywhere.</p><PasswordField value={password} onChange={setPassword} error={short ? "Use at least 10 characters" : undefined} /></div>}
    </Dialog>
  );
}

function AddMember({ onClose }: { onClose: () => void }) {
  const [form, setForm] = useState(() => ({ name: "", login: "", role: "operator" as Role, password: temporaryPassword() }));
  const [tried, setTried] = useState(false);
  const roles = useRoles().data;
  const add = useAction({ run: () => call(client.POST("/api/v1/team", { body: { ...form, name: form.name.trim(), login: form.login.trim() } })), refresh: [keys.team] });
  const set = (patch: Partial<typeof form>) => { if (add.error) add.reset(); setForm((f) => ({ ...f, ...patch })); };
  const errors = {
    name: form.name.trim() ? undefined : "Enter their name",
    login: !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.login.trim()) ? "Enter a full email address" : add.error instanceof ApiError && add.error.status === 409 ? add.error.message : undefined,
    password: form.password.length >= 10 ? undefined : "Use at least 10 characters",
  };
  const submit = (e: FormEvent) => { e.preventDefault(); setTried(true); if (!errors.name && !errors.login && !errors.password) add.mutate(); };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} size="sm" title={add.data ? `${add.data.name} is on the team` : "Add someone"}
      footer={!add.data && <><Button variant="ghost" onClick={onClose}>Cancel</Button><Button type="submit" form="add-member" variant="primary" loading={add.isPending}>Add to team</Button></>}>
      {add.data?.existing_login ? <Existing name={add.data.name} onClose={onClose} /> : add.data ? <HandOver name={add.data.name} login={add.data.login} password={form.password} onClose={onClose} /> : (
        <form id="add-member" noValidate onSubmit={submit} className="space-y-4">
          <Field label="Name" error={tried ? errors.name : undefined}><Input autoFocus autoComplete="off" value={form.name} onChange={(e) => set({ name: e.target.value })} /></Field>
          <Field label="Email" error={tried ? errors.login : undefined}><Input type="email" autoComplete="off" value={form.login} onChange={(e) => set({ login: e.target.value })} /></Field>
          <Field label="Role" hint={roles?.find((r) => r.key === form.role)?.description}><Select value={form.role} onChange={(e) => set({ role: e.target.value as Role })}><RoleOptions /></Select></Field>
          <PasswordField value={form.password} onChange={(password) => set({ password })} error={tried ? errors.password : undefined} />
        </form>
      )}
    </Dialog>
  );
}
