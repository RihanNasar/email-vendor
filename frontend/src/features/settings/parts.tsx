/** Layout shared by the settings sections. */
import { cloneElement, isValidElement, useId, type ComponentProps, type ReactNode } from "react";
import { Lock } from "lucide-react";
import { cn } from "@/lib/cn";
import { Button, Input } from "@/ui";
import { UnsavedGuard } from "./use-unsaved";

export function Section({ title, intro, actions, children }: { title: string; intro?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <div className="max-w-3xl">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0 flex-1 basis-64"><h2 className="text-2xl">{title}</h2>{intro && <p className="mt-1 max-w-prose text-muted">{intro}</p>}</div>
        {actions}
      </div>
      {children}
    </div>
  );
}

export const Locked = ({ children }: { children: ReactNode }) => (
  <p className="mb-4 flex items-start gap-2.5 rounded border border-line bg-sunken px-3 py-2.5"><Lock className="mt-0.5 size-4 shrink-0 text-muted" aria-hidden /><span>{children}</span></p>
);
export const OWNER_ONLY = "Only a workspace owner can change this. You can see it so you know how things are set up.";
export const VIEW_ONLY = "Your account can view but not change things. Ask an owner if you need to.";

export function Group({ title, intro, children }: { title: string; intro?: ReactNode; children: ReactNode }) {
  return (
    <section className="border-b border-line last:border-b-0">
      <div className="px-4 pb-1 pt-4"><h3 className="text-lg">{title}</h3>{intro && <p className="text-sm text-muted">{intro}</p>}</div>
      <div className="px-4 pb-4">{children}</div>
    </section>
  );
}

/** Label and help on the left, the control on the right; stacked on a phone. */
export function Row({ label, hint, error, children }: { label: string; hint?: ReactNode; error?: string; children: ReactNode }) {
  const id = useId();
  const note = error || hint ? `${id}-note` : undefined;
  return (
    <div className="grid items-start gap-x-6 gap-y-1.5 py-2.5 sm:grid-cols-[minmax(0,1fr)_260px]">
      <div className="sm:pt-1.5">
        <label htmlFor={id} className="block font-medium">{label}</label>
        {!error && hint && <p id={note} className="text-sm text-muted">{hint}</p>}
        {error && <p id={note} className="text-sm text-over">{error}</p>}
      </div>
      {isValidElement<Record<string, unknown>>(children) ? cloneElement(children, { id, "aria-describedby": note, "aria-invalid": error ? true : undefined }) : children}
    </div>
  );
}

export function UnitInput({ unit, className, ...props }: ComponentProps<typeof Input> & { unit: string }) {
  return (
    <span className={cn("relative block w-36", className)}>
      <Input inputMode="decimal" className="num pr-16" {...props} />
      <span aria-hidden className="pointer-events-none absolute inset-y-0 right-2.5 flex items-center text-sm text-muted">{unit}</span>
    </span>
  );
}

/** Stays in reach while there is something to save, and stops people leaving without noticing. */
export function SaveBar({ dirty, saving, onDiscard, action = "Save changes" }: { dirty: boolean; saving: boolean; onDiscard: () => void; action?: string }) {
  return (
    <>
      <UnsavedGuard when={dirty && !saving} />
      {dirty && (
        <div className="sticky bottom-3 z-10 mt-4 flex items-center justify-end gap-2 rounded border border-action bg-panel px-4 py-2.5 shadow-pop">
          <span className="mr-auto font-medium" role="status">Not saved yet</span>
          <Button variant="ghost" onClick={onDiscard} disabled={saving}>Discard</Button>
          <Button type="submit" variant="primary" loading={saving}>{action}</Button>
        </div>
      )}
    </>
  );
}

const LETTERS = "abcdefghjkmnpqrstuvwxyz23456789";
/** Easy to read out over the phone: no l, 1, o or 0. */
export function temporaryPassword(): string {
  const values = crypto.getRandomValues(new Uint32Array(12));
  return [...values].map((v, i) => (i && i % 4 === 0 ? "-" : "") + LETTERS[v % LETTERS.length]).join("");
}
