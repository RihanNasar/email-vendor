import { forwardRef, useId, type ComponentProps, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes, cloneElement, isValidElement } from "react";
import * as C from "@radix-ui/react-checkbox";
import * as SW from "@radix-ui/react-switch";
import { Check, ChevronDown, Minus } from "lucide-react";
import { cn } from "@/lib/cn";

const CONTROL =
  "w-full rounded border border-edge/70 bg-panel px-3 text-base text-ink transition-colors hover:border-edge focus-visible:border-action focus-visible:ring-1 focus-visible:ring-offset-0 disabled:bg-sunken disabled:text-muted aria-[invalid=true]:border-over";

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(function Input({ className, ...props }, ref) {
  return <input ref={ref} className={cn(CONTROL, "h-10", className)} {...props} />;
});

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(function Textarea({ className, rows = 4, ...props }, ref) {
  return <textarea ref={ref} rows={rows} className={cn(CONTROL, "scroll-thin resize-y py-2 leading-relaxed", className)} {...props} />;
});

/** A native select: right on phones, quick on the keyboard. */
export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(function Select({ className, children, ...props }, ref) {
  return (
    <span className={cn("relative block", className)}>
      <select ref={ref} className={cn(CONTROL, "h-10 appearance-none pr-8")} {...props}>{children}</select>
      <ChevronDown className="pointer-events-none absolute right-2.5 top-1/2 size-4 -translate-y-1/2 text-muted" aria-hidden />
    </span>
  );
});

/** Label, help and error for one control. The control gets its id and aria attributes from here. */
export function Field({ label, hint, error, children, className, optional }: { label: ReactNode; hint?: ReactNode; error?: string; children: ReactNode; className?: string; optional?: boolean }) {
  const id = useId();
  const described = error ? `${id}-error` : hint ? `${id}-hint` : undefined;
  const control = isValidElement<Record<string, unknown>>(children)
    ? cloneElement(children, { id: children.props.id ?? id, "aria-describedby": described, "aria-invalid": error ? true : undefined })
    : children;
  return (
    <div className={cn("space-y-1.5", className)}>
      <label htmlFor={id} className="flex items-baseline gap-1.5 text-sm font-medium">
        {label}
        {optional && <span className="font-normal text-muted">optional</span>}
      </label>
      {control}
      {error ? <p id={`${id}-error`} className="text-sm text-over">{error}</p> : hint ? <p id={`${id}-hint`} className="text-sm text-muted">{hint}</p> : null}
    </div>
  );
}

export function Checkbox({ className, label, ...props }: ComponentProps<typeof C.Root> & { label?: ReactNode }) {
  const id = useId();
  const box = (
    <C.Root id={id} className={cn("grid size-[18px] shrink-0 place-items-center rounded-sm border border-edge bg-panel data-[state=checked]:border-action data-[state=checked]:bg-action data-[state=indeterminate]:border-action data-[state=indeterminate]:bg-action", className)} {...props}>
      <C.Indicator className="text-action-ink">{props.checked === "indeterminate" ? <Minus className="size-3.5" strokeWidth={3} /> : <Check className="size-3.5" strokeWidth={3} />}</C.Indicator>
    </C.Root>
  );
  return label ? <div className="flex items-start gap-2.5">{box}<label htmlFor={id} className="text-base">{label}</label></div> : box;
}

export function Switch(props: ComponentProps<typeof SW.Root>) {
  return (
    <SW.Root {...props} className={cn("inline-flex h-[22px] w-10 shrink-0 items-center rounded-full border border-edge bg-sunken p-0.5 transition-colors data-[state=checked]:border-action data-[state=checked]:bg-action disabled:opacity-45", props.className)}>
      <SW.Thumb className="size-4 rounded-full bg-edge transition-transform data-[state=checked]:translate-x-[18px] data-[state=checked]:bg-action-ink" />
    </SW.Root>
  );
}

/** Two to five choices, all visible at once. */
export function Segmented<T extends string>({ value, onChange, options, label, size = "md", disabled }: { value: T; onChange: (value: T) => void; options: { value: T; label: ReactNode; count?: number; disabled?: boolean }[]; label: string; size?: "sm" | "md"; disabled?: boolean }) {
  const name = useId();
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex max-w-full overflow-x-auto rounded bg-ink/[0.08] p-1">
      {options.map((o) => (
        <label key={o.value} className={cn("relative inline-flex cursor-pointer select-none items-center gap-1.5 whitespace-nowrap rounded-sm font-medium transition-colors has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-action", size === "sm" ? "h-7 px-2.5 text-sm" : "h-8 px-3.5 text-base", value === o.value ? "bg-panel text-ink shadow-[0_1px_2px_rgb(var(--shadow)/0.18)]" : "text-ink/75 hover:text-ink", (disabled || o.disabled) && "pointer-events-none opacity-45")}>
          <input type="radio" name={name} checked={value === o.value} disabled={disabled || o.disabled} onChange={() => onChange(o.value)} className="absolute inset-0 cursor-pointer opacity-0" />
          {o.label}
          {o.count != null && <span className="num font-normal opacity-75">{o.count}</span>}
        </label>
      ))}
    </div>
  );
}
