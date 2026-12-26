import { useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { Check, Loader2 } from "lucide-react";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { MODE } from "@/lib/labels";
import { Button, Input, Select, Textarea, TRUST_TEXT, TrustBox, trustOf } from "@/ui";
import { currencyOptions, type FieldType } from "./fields";

const SOURCE: Record<S["FieldMeta"]["source"], string> = { email: "From the email", document: "From a document", user: "Entered by hand", v1: "From the old system" };

interface Props {
  label: string;
  type?: FieldType | "email";
  /** As shown. Empty string when there is no value. */
  text: string;
  /** As edited. */
  raw: string;
  meta?: S["FieldMeta"];
  missing?: boolean;
  disabled?: boolean;
  startOpen?: boolean;
  currency?: string | null;
  /** Rejects when it was not saved. Returns false when the text cannot be saved. */
  onSave: (text: string, currency?: string) => Promise<unknown> | false;
  onConfirm?: () => Promise<unknown>;
  onClose?: () => void;
  className?: string;
}

/** One value in its trust box. Click to edit in place: Enter or leaving saves, Escape puts it back. */
export function FieldCell({ label, type = "text", text, raw, meta, missing, disabled, startOpen, currency, onSave, onConfirm, onClose, className }: Props) {
  const [editing, setEditing] = useState(Boolean(startOpen));
  const [value, setValue] = useState(raw);
  const [code, setCode] = useState(currency ?? "USD");
  const [saving, setSaving] = useState<string | null>(null);
  const [error, setError] = useState("");
  const box = useRef<HTMLDivElement>(null);
  const trust = trustOf(meta);

  const open = () => { setValue(raw); setCode(currency ?? "USD"); setError(""); setEditing(true); };
  const close = (refocus: boolean) => {
    setEditing(false);
    onClose?.();
    if (refocus) requestAnimationFrame(() => box.current?.querySelector<HTMLElement>("button")?.focus());
  };
  const wait = (job: Promise<unknown>, shown: string) => { setSaving(shown); void job.catch(() => {}).finally(() => setSaving(null)); };
  const save = (next: string, refocus: boolean, byEnter = false) => {
    if (next === raw && (type !== "money" || code === (currency ?? "USD") || !next)) {
      // Enter on a value AI read, without changing it, means "yes, that is right".
      if (byEnter && trust !== "verified" && onConfirm && raw) wait(onConfirm(), text);
      return close(refocus);
    }
    const job = onSave(next, code);
    if (!job) return setError("That is not a number");
    wait(job, type === "mode" ? (MODE[next as keyof typeof MODE] ?? "") : type === "yesno" ? (next === "yes" ? "Yes" : "No") : next);
    close(refocus);
  };
  const keys = (e: KeyboardEvent<HTMLElement>) => {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(true); }
    if (e.key === "Enter" && !(type === "long" && !e.metaKey && !e.ctrlKey)) { e.preventDefault(); save(value, true, true); }
  };

  let control: ReactNode;
  const common = { "aria-label": label, autoFocus: true, onKeyDown: keys } as const;
  if (type === "mode") control = <Select {...common} value={value} onChange={(e) => { setValue(e.target.value); save(e.target.value, true); }}><option value="">Not decided</option>{Object.entries(MODE).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select>;
  else if (type === "yesno") control = <Select {...common} value={value} onChange={(e) => { setValue(e.target.value); save(e.target.value, true); }}><option value="no">No</option><option value="yes">Yes</option></Select>;
  else if (type === "long") control = <Textarea {...common} rows={3} value={value} onChange={(e) => setValue(e.target.value)} />;
  else control = (
    <span className="flex gap-1.5">
      {type === "money" && <Select aria-label="Currency" value={code} onKeyDown={keys} onChange={(e) => setCode(e.target.value)} className="w-20 shrink-0">{currencyOptions(currency).map((c) => <option key={c}>{c}</option>)}</Select>}
      <Input {...common} type={type === "date" ? "date" : type === "email" ? "email" : "text"} inputMode={type === "number" || type === "money" ? "decimal" : undefined}
        aria-invalid={error ? true : undefined} value={value} onFocus={(e) => e.target.select()} onChange={(e) => { setValue(e.target.value); setError(""); }} />
    </span>
  );

  const evidence = meta && !meta.verified && (
    <>
      <p className="text-sm">{SOURCE[meta.source]}{meta.evidence ? <>: <q className="font-medium">{meta.evidence}</q></> : ""}</p>
      {trust === "doubtful" && <p className="mt-1 text-sm text-flag-text">{TRUST_TEXT.doubtful}</p>}
    </>
  );
  const hint = meta && !meta.verified
    ? `${SOURCE[meta.source]}${meta.evidence ? `: “${meta.evidence}”` : ""}. ${trust === "doubtful" ? "AI is not sure, please check." : "Not checked yet."}`
    : undefined;

  return (
    <div ref={box} className={cn("relative min-w-0", className)}
      onBlur={editing ? (e) => { if (!e.currentTarget.contains(e.relatedTarget)) save(value, false); } : undefined}>
      <span className="block truncate text-sm text-muted">{label}</span>
      {editing ? (
        <>
          {control}
          {(evidence || error) && (
            <div className="absolute left-0 top-full z-20 mt-1 w-72 max-w-[calc(100vw-3rem)] rounded border border-line bg-panel p-3 shadow-pop">
              {error && <p role="alert" className="text-sm text-over">{error}</p>}
              {evidence}
              {evidence && onConfirm && <Button size="sm" className="mt-2" icon={<Check className="size-4" />} onMouseDown={(e) => e.preventDefault()} onClick={() => { wait(onConfirm(), text); close(true); }}>This is right</Button>}
            </div>
          )}
        </>
      ) : saving != null ? (
        <span className="flex h-8 items-center gap-2 px-0 text-muted"><span className="truncate">{saving || "Clearing"}</span><Loader2 className="ml-auto size-3.5 shrink-0 animate-spin" aria-label="Saving" /></span>
      ) : missing ? (
        <button type="button" disabled={disabled} onClick={open} aria-label={`${label}: missing${disabled ? "" : ", add it"}`}
          className="flex h-8 w-full items-center justify-between gap-2 rounded-sm border border-flag bg-flag-soft px-2 text-left font-medium text-flag-text enabled:hover:brightness-95">
          Missing{!disabled && <span className="text-sm font-normal underline underline-offset-2">Add</span>}
        </button>
      ) : text ? (
        <TrustBox trust={trust} title={hint} onClick={disabled ? undefined : open} className={cn("text-md font-medium", trust === "verified" && "-mx-2 border-transparent", trust === "verified" && !disabled && "hover:border-transparent hover:bg-ink/[0.06]", type === "long" ? "min-h-8 py-1 [&>span]:whitespace-pre-wrap" : "h-8")}>{text}</TrustBox>
      ) : (
        <button type="button" disabled={disabled} onClick={open} aria-label={`${label}: empty${disabled ? "" : ", add it"}`} className="-mx-2 flex h-8 items-center rounded-sm px-2 text-left text-md text-muted enabled:underline enabled:decoration-edge/50 enabled:decoration-dotted enabled:underline-offset-4 enabled:hover:bg-ink/[0.06]">
          {disabled ? "Not given" : "Add"}
        </button>
      )}
    </div>
  );
}
