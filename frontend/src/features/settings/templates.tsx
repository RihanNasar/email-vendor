import { useState, type FormEvent } from "react";
import { Pencil, Plus, TextQuote, Trash2 } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { keys, useAction, useCanEdit, useTemplates } from "@/api/hooks";
import { Button, Confirm, Dialog, Empty, ErrorState, Field, IconButton, Input, Panel, SkeletonRows, Textarea } from "@/ui";
import { Locked, Section, VIEW_ONLY } from "./parts";

type Template = S["TemplateOut"];

export function TemplateSettings() {
  const canEdit = useCanEdit();
  const templates = useTemplates();
  const [editing, setEditing] = useState<Template | "new" | null>(null);
  const [removing, setRemoving] = useState<Template | null>(null);
  const remove = useAction({
    run: (t: Template) => call(client.DELETE("/api/v1/templates/{template_id}", { params: { path: { template_id: t.id } } })),
    refresh: [keys.templates], success: (_, t) => `Deleted ${t.name}`, onDone: () => setRemoving(null),
  });
  const add = canEdit && <Button variant="primary" icon={<Plus className="size-4" />} onClick={() => setEditing("new")}>Add template</Button>;
  return (
    <Section title="Reply templates" intro="Ready-made text to drop into a reply. Shared with the whole team." actions={!!templates.data?.length && add}>
      {!canEdit && <Locked>{VIEW_ONLY}</Locked>}
      <Panel flush>
        {templates.isPending ? <SkeletonRows rows={3} /> : templates.isError ? <ErrorState error={templates.error} retry={() => void templates.refetch()} />
          : !templates.data.length ? <Empty icon={<TextQuote />} title="No templates yet" action={add}>Save the answers you keep typing, like bank details or how free time works.</Empty>
          : (
            <ul className="divide-y divide-line">
              {templates.data.map((t) => (
                <li key={t.id} className="flex items-start gap-3 px-4 py-3">
                  <div className="min-w-0 flex-1"><p className="font-medium">{t.name}</p><p className="line-clamp-2 whitespace-pre-line text-sm text-muted">{t.body}</p></div>
                  {canEdit && <><IconButton className="text-muted" label={`Edit ${t.name}`} onClick={() => setEditing(t)}><Pencil /></IconButton><IconButton label={`Delete ${t.name}`} className="-ml-2 text-muted" onClick={() => setRemoving(t)}><Trash2 /></IconButton></>}
                </li>
              ))}
            </ul>
          )}
      </Panel>
      {editing && <TemplateDialog template={editing === "new" ? undefined : editing} onClose={() => setEditing(null)} />}
      <Confirm open={Boolean(removing)} onOpenChange={(o) => !o && setRemoving(null)} title={`Delete ${removing?.name}?`} action="Delete template" pending={remove.isPending} onConfirm={() => removing && remove.mutate(removing)}>
        It goes for everyone on the team. Replies already sent are not affected.
      </Confirm>
    </Section>
  );
}

function TemplateDialog({ template, onClose }: { template?: Template; onClose: () => void }) {
  const [start] = useState({ name: template?.name ?? "", body: template?.body ?? "" });
  const [form, setForm] = useState(start);
  const [tried, setTried] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const save = useAction({
    run: () => (template ? call(client.PUT("/api/v1/templates/{template_id}", { params: { path: { template_id: template.id } }, body: form })) : call(client.POST("/api/v1/templates", { body: form }))),
    refresh: [keys.templates], success: template ? "Saved" : "Template added", onDone: onClose,
  });
  const close = () => (form.body !== start.body || form.name !== start.name ? setLeaving(true) : onClose());
  const submit = (e: FormEvent) => { e.preventDefault(); setTried(true); if (form.name.trim() && form.body.trim()) save.mutate(); };
  return (
    <Dialog open onOpenChange={(o) => !o && close()} title={template ? `Edit ${template.name}` : "Add a template"}
      footer={<><Button variant="ghost" onClick={close}>Cancel</Button><Button type="submit" form="template-form" variant="primary" loading={save.isPending}>{template ? "Save changes" : "Add template"}</Button></>}>
      <form id="template-form" noValidate onSubmit={submit} className="space-y-4">
        <Field label="Name" hint="Only your team sees it" error={tried && !form.name.trim() ? "Enter a name" : undefined}><Input autoFocus maxLength={100} value={form.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} /></Field>
        <Field label="Text" error={tried && !form.body.trim() ? "Write the text" : undefined}><Textarea rows={10} value={form.body} onChange={(e) => setForm((f) => ({ ...f, body: e.target.value }))} /></Field>
      </form>
      <Confirm open={leaving} onOpenChange={setLeaving} title="Discard what you typed?" action="Discard" onConfirm={onClose}>Your changes have not been saved.</Confirm>
    </Dialog>
  );
}
