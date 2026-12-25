import { useState, type FormEvent } from "react";
import { Pencil, Plus, Tags, Trash2 } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { keys, useAction, useCanEdit, useLabels } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { Button, Checkbox, Confirm, Dialog, Empty, ErrorState, Field, IconButton, Input, Panel, SkeletonRows, Tag, Textarea } from "@/ui";
import { Locked, Section, VIEW_ONLY } from "./parts";

type Label = S["LabelOut"];
const COLORS = ["#2f6f8f", "#0b5f59", "#5b7f2b", "#a3541c", "#b03a5b", "#6d4aa8", "#3d5aa9", "#5f6b6a"];

export function LabelSettings() {
  const canEdit = useCanEdit();
  const labels = useLabels();
  const [editing, setEditing] = useState<Label | "new" | null>(null);
  const [removing, setRemoving] = useState<Label | null>(null);
  const remove = useAction({
    run: (l: Label) => call(client.DELETE("/api/v1/labels/{label_id}", { params: { path: { label_id: l.id } } })),
    refresh: [keys.labels, keys.threads], success: (_, l) => `Deleted ${l.name}`, onDone: () => setRemoving(null),
  });
  const add = canEdit && <Button variant="primary" icon={<Plus className="size-4" />} onClick={() => setEditing("new")}>Add label</Button>;
  return (
    <Section title="Labels" intro="New conversations get these by themselves, from the description and words you give each one." actions={!!labels.data?.length && add}>
      {!canEdit && <Locked>{VIEW_ONLY}</Locked>}
      <Panel flush>
        {labels.isPending ? <SkeletonRows rows={4} /> : labels.isError ? <ErrorState error={labels.error} retry={() => void labels.refetch()} />
          : !labels.data.length ? <Empty icon={<Tags />} title="No labels yet" action={add}>Labels group mail your way, for example "Key account" or "Reefer".</Empty>
          : (
            <ul className="divide-y divide-line">
              {labels.data.map((l) => (
                <li key={l.id} className="flex items-start gap-3 px-4 py-3">
                  <span aria-hidden className="mt-1 size-3 shrink-0 rounded-[2px]" style={{ background: l.color }} />
                  <div className="min-w-0 flex-1">
                    <p className="flex items-center gap-2"><span className={cn("truncate font-medium", !l.active && "text-muted")}>{l.name}</span>{!l.active && <Tag>Switched off</Tag>}</p>
                    <p className="text-sm text-muted">{l.description || "No description, so only the words below are matched."}</p>
                    {l.keywords.length > 0 && <p className="mt-0.5 text-sm">Words: {l.keywords.join(", ")}</p>}
                  </div>
                  {canEdit && <><IconButton className="text-muted" label={`Edit ${l.name}`} onClick={() => setEditing(l)}><Pencil /></IconButton><IconButton label={`Delete ${l.name}`} className="-ml-2 text-muted" onClick={() => setRemoving(l)}><Trash2 /></IconButton></>}
                </li>
              ))}
            </ul>
          )}
      </Panel>
      {editing && <LabelDialog label={editing === "new" ? undefined : editing} onClose={() => setEditing(null)} />}
      <Confirm open={Boolean(removing)} onOpenChange={(o) => !o && setRemoving(null)} title={`Delete ${removing?.name}?`} action="Delete label" pending={remove.isPending} onConfirm={() => removing && remove.mutate(removing)}>
        It comes off every conversation that has it. To only stop using it for new mail, edit it and switch it off.
      </Confirm>
    </Section>
  );
}

function LabelDialog({ label, onClose }: { label?: Label; onClose: () => void }) {
  const [form, setForm] = useState({ name: label?.name ?? "", description: label?.description ?? "", keywords: label?.keywords.join(", ") ?? "", color: label?.color ?? COLORS[0], active: label?.active ?? true });
  const [tried, setTried] = useState(false);
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));
  const save = useAction({
    run: () => {
      const body = { ...form, name: form.name.trim(), description: form.description.trim(), keywords: [...new Set(form.keywords.split(/[,\n]/).map((k) => k.trim()).filter(Boolean))] };
      return label ? call(client.PUT("/api/v1/labels/{label_id}", { params: { path: { label_id: label.id } }, body })) : call(client.POST("/api/v1/labels", { body }));
    },
    refresh: [keys.labels, keys.threads], success: label ? "Saved" : "Label added", onDone: onClose,
  });
  const submit = (e: FormEvent) => { e.preventDefault(); setTried(true); if (form.name.trim()) save.mutate(); };
  const colors = COLORS.includes(form.color.toLowerCase()) ? COLORS : [...COLORS, form.color];
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} size="sm" title={label ? `Edit ${label.name}` : "Add a label"}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button type="submit" form="label-form" variant="primary" loading={save.isPending}>{label ? "Save changes" : "Add label"}</Button></>}>
      <form id="label-form" noValidate onSubmit={submit} className="space-y-4">
        <Field label="Name" error={tried && !form.name.trim() ? "Enter a name" : undefined}><Input autoFocus maxLength={100} value={form.name} onChange={(e) => set({ name: e.target.value })} /></Field>
        <Field label="When does it apply?" optional hint="AI reads this. Write it the way you would tell a new colleague."><Textarea rows={3} placeholder="The customer is asking about temperature controlled cargo" value={form.description} onChange={(e) => set({ description: e.target.value })} /></Field>
        <Field label="Words to look for" optional hint="Separated by commas. Used with or without AI."><Input placeholder="reefer, frozen, chilled" value={form.keywords} onChange={(e) => set({ keywords: e.target.value })} /></Field>
        <div role="radiogroup" aria-label="Colour">
          <p className="mb-2 text-sm font-medium">Colour</p>
          <div className="flex flex-wrap gap-2.5">
            {colors.map((c, i) => (
              <label key={c} className={cn("relative size-8 cursor-pointer rounded border-2 has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-action has-[:focus-visible]:ring-offset-2 has-[:focus-visible]:ring-offset-panel", form.color.toLowerCase() === c.toLowerCase() ? "border-ink" : "border-transparent")}>
                <input type="radio" name="color" className="absolute inset-0 cursor-pointer opacity-0" aria-label={`Colour ${i + 1}`} checked={form.color.toLowerCase() === c.toLowerCase()} onChange={() => set({ color: c })} />
                <span aria-hidden className="absolute inset-[3px] rounded-[2px]" style={{ background: c }} />
              </label>
            ))}
          </div>
        </div>
        <Checkbox label="Use it for new mail" checked={form.active} onCheckedChange={(on) => set({ active: on === true })} />
      </form>
    </Dialog>
  );
}
