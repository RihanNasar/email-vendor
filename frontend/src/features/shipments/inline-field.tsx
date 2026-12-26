import { useRef, useState, type ReactNode } from "react";
import { Loader2, Pencil } from "lucide-react";
import { cn } from "@/lib/cn";
import { Input, Select, Textarea } from "@/ui";

interface Props {
  label: string;
  value: string;
  /** How the saved value reads. Defaults to the value itself. */
  show?: ReactNode;
  type?: "text" | "date" | "number" | "email" | "long";
  options?: { value: string; label: string }[];
  mono?: boolean;
  hint?: (typed: string) => ReactNode;
  canEdit: boolean;
  /** Resolves when saved; a rejection keeps the field open with what was typed. */
  onSave: (value: string) => Promise<unknown>;
}

/** Reads as text, turns into its control when pressed. Enter or leaving it saves, Escape puts it back. */
export function InlineField({ label, value, show, type = "text", options, mono, hint, canEdit, onSave }: Props) {
  const [draft, setDraft] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const finished = useRef(false);
  const editing = draft !== null;

  const close = (refocus: boolean) => {
    finished.current = true;
    setDraft(null);
    if (refocus) requestAnimationFrame(() => button.current?.focus());
  };
  const save = async (next: string, refocus: boolean) => {
    if (finished.current || saving) return;
    if (next.trim() === value) return close(refocus);
    setSaving(true);
    try { await onSave(next.trim()); close(refocus); } catch { /* the toast says why; keep what was typed */ } finally { setSaving(false); }
  };
  const control = {
    value: draft ?? "", autoFocus: true, "aria-label": label, disabled: saving,
    onBlur: () => void save(draft ?? "", false),
    onKeyDown: (e: React.KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(true); }
      if (e.key === "Enter" && type !== "long") { e.preventDefault(); void save(draft ?? "", true); }
    },
  };

  return (
    <div className="grid grid-cols-[116px_minmax(0,1fr)] items-start gap-x-2">
      <span className="flex min-h-8 items-center text-sm text-muted max-md:min-h-11">{label}</span>
      {editing ? (
        <div className="relative">
          {options
            ? <Select {...control} onChange={(e) => { setDraft(e.target.value); void save(e.target.value, true); }}>{options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</Select>
            : type === "long"
              ? <Textarea rows={3} {...control} onChange={(e) => setDraft(e.target.value)} />
              : <Input {...control} className={cn("h-8", mono && "font-ref text-sm", type === "number" && "num")} type={type === "date" ? "date" : "text"} inputMode={type === "number" ? "decimal" : type === "email" ? "email" : undefined}
                  autoComplete="off" spellCheck={type === "text" && !mono} onFocus={(e) => { if (type !== "date") e.target.select(); }}
                  onChange={(e) => setDraft(mono ? e.target.value.toUpperCase() : e.target.value)} />}
          {saving && <Loader2 className="absolute right-2 top-2 size-4 animate-spin text-muted" aria-label="Saving" />}
          {hint && <p className="mb-1 mt-1 text-xs text-muted">{hint(draft ?? "")}</p>}
        </div>
      ) : canEdit ? (
        <button ref={button} type="button" onClick={() => { finished.current = false; setDraft(value); }} aria-label={`${label}: ${value || "empty"}. Change`}
          className="group -mx-1.5 flex min-h-8 w-[calc(100%+12px)] items-center gap-2 rounded px-1.5 py-1 text-left hover:bg-ink/[0.05] max-md:min-h-11">
          <span className={cn("min-w-0 flex-1 break-words", type === "long" && "whitespace-pre-wrap", !value && "text-muted")}>{value ? (show ?? value) : "Add"}</span>
          <Pencil className="size-3.5 shrink-0 text-muted opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100" aria-hidden />
        </button>
      ) : (
        <span className={cn("min-h-8 break-words py-1.5 max-md:min-h-11 max-md:py-3", type === "long" && "whitespace-pre-wrap", !value && "text-muted")}>{value ? (show ?? value) : "Not set"}</span>
      )}
    </div>
  );
}
