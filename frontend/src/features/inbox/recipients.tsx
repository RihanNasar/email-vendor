import { useId, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";
import { call, client } from "@/api/client";
import { keys } from "@/api/hooks";
import { showAddress } from "@/lib/address";
import { cn } from "@/lib/cn";
import { useDebounced } from "@/lib/use-debounced";
import { isEmail, parseAddresses } from "./text";

/** Addresses as chips. Paste a list, or type part of a customer's or vendor's name to find them. */
export function Recipients({ label, value, onChange, autoFocus, id, className, hideLabel }: { label: string; value: string[]; onChange: (value: string[]) => void; autoFocus?: boolean; id?: string; className?: string; hideLabel?: boolean }) {
  const [text, setText] = useState("");
  const uid = useId();
  const list = `${uid}-people`;
  const people = useSuggestions(text);
  const add = (raw: string) => {
    const next = parseAddresses(raw).filter((a) => !value.some((v) => v.toLowerCase() === a.toLowerCase()));
    if (next.length) onChange([...value, ...new Set(next)]);
    setText("");
  };
  return (
    <div className={cn("flex min-h-9 flex-wrap items-center gap-1 py-1", className)}>
      <label htmlFor={id ?? uid} className={hideLabel ? "sr-only" : "w-8 shrink-0 text-sm text-muted"}>{label}</label>
      {value.map((address) => (
        <span key={address} className={cn("inline-flex h-[26px] max-w-full items-center gap-0.5 rounded-sm border pl-2 text-sm", isEmail(address) ? "border-edge/50 bg-panel" : "border-over bg-over-soft text-over")}>
          <span className="truncate">{showAddress(address)}</span>
          {!isEmail(address) && <span className="sr-only">(not an email address)</span>}
          <button type="button" aria-label={`Remove ${showAddress(address)}`} onClick={() => onChange(value.filter((a) => a !== address))} className="grid size-6 shrink-0 place-items-center rounded-sm text-muted hover:text-ink"><X className="size-3.5" /></button>
        </span>
      ))}
      <input id={id ?? uid} list={list} value={text} autoFocus={autoFocus} autoComplete="off" autoCapitalize="none" spellCheck={false} inputMode="email"
        placeholder={value.length ? undefined : "Name, email address or WhatsApp number"}
        className="h-7 min-w-32 flex-1 bg-transparent px-1 text-base focus-visible:ring-0"
        onChange={(e) => {
          const next = e.target.value;
          // Picking a suggestion arrives as a whole address at once.
          if (/[,;\n]/.test(next) || people.some((p) => p.email === next)) add(next); else setText(next);
        }}
        onPaste={(e) => { const pasted = e.clipboardData.getData("text"); if (/[,;\n@]/.test(pasted)) { e.preventDefault(); add(text + pasted); } }}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && text.trim()) { e.stopPropagation(); add(text); } // not in the list yet, so do not send past it
          else if ((e.key === "Enter" && !e.metaKey && !e.ctrlKey) || (e.key === " " && isEmail(text.trim()))) { e.preventDefault(); if (text.trim()) add(text); }
          else if (e.key === "Backspace" && !text && value.length) onChange(value.slice(0, -1));
        }}
        onBlur={() => { if (text.trim()) add(text); }} />
      <datalist id={list}>{people.map((p) => <option key={p.email} value={p.email}>{p.name}</option>)}</datalist>
    </div>
  );
}

function useSuggestions(text: string) {
  const q = useDebounced(text.trim(), 200);
  const enabled = q.length >= 2;
  const query = { q, limit: 6 };
  const partners = useQuery({ queryKey: [...keys.partners, "list", query], enabled, queryFn: () => call(client.GET("/api/v1/partners", { params: { query } })) });
  const customers = useQuery({ queryKey: [...keys.customers, "list", query], enabled, queryFn: () => call(client.GET("/api/v1/customers", { params: { query } })) });
  if (!enabled) return [];
  return [
    ...(customers.data?.items ?? []).map((c) => ({ name: c.name, email: c.email })),
    ...(partners.data?.items ?? []).map((p) => ({ name: p.company, email: p.email })),
  ].filter((p): p is { name: string; email: string } => Boolean(p.email));
}
