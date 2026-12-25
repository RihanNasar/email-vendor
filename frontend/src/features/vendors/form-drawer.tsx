import { useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Button, Confirm, Drawer } from "@/ui";

/** A form in a side panel. Closing with unsaved typing asks first; saving with a mistake goes to the mistake. */
export function FormDrawer({ open, onClose, title, dirty, onSave, saving, action, children }: { open: boolean; onClose: () => void; title: string; dirty: boolean; onSave: () => void; saving: boolean; action: string; children: ReactNode }) {
  const id = useId();
  const form = useRef<HTMLFormElement>(null);
  const [leaving, setLeaving] = useState(false);
  const close = () => (dirty ? setLeaving(true) : onClose());
  const submit = (e: FormEvent) => {
    e.preventDefault();
    onSave();
    window.setTimeout(() => form.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus(), 0);
  };
  return (
    <>
      <Drawer open={open} onOpenChange={(next) => !next && close()} title={title}
        footer={<><Button variant="ghost" onClick={close}>Cancel</Button><Button type="submit" form={id} variant="primary" loading={saving}>{action}</Button></>}>
        <form id={id} ref={form} onSubmit={submit} noValidate className="space-y-7">{children}</form>
      </Drawer>
      <Confirm open={leaving} onOpenChange={setLeaving} title="Discard what you typed?" action="Discard" onConfirm={() => { setLeaving(false); onClose(); }}>
        Your changes have not been saved.
      </Confirm>
    </>
  );
}

export function FormSection({ title, hint, children }: { title: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <fieldset className="space-y-4">
      <legend className="mb-3 w-full border-b border-line pb-1.5 font-head text-lg font-semibold">{title}</legend>
      {hint && <p className="!-mt-1 text-sm text-muted">{hint}</p>}
      {children}
    </fieldset>
  );
}
