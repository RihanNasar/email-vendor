/** Pieces shared by record pages: files, history, notes, charge lines, confirmation. */
import { useState, type ReactNode } from "react";
import { Copy, Download, FileText, Image as ImageIcon, Plus, Sheet, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { fileUrl, type S } from "@/api/client";
import { cn } from "@/lib/cn";
import { fmtAgo, fmtDateTime, fmtMoney, fmtSize } from "@/lib/format";
import { DOC_TYPE } from "@/lib/labels";
import { ActorMark } from "./avatar";
import { Button, buttonClass, IconButton } from "./button";
import { Input, Textarea } from "./form";
import { Dialog, Tooltip } from "./overlay";

const canPreview = (f: S["FileOut"]) => f.content_type === "application/pdf" || /^image\/(png|jpeg|gif|webp)$/.test(f.content_type);

export function FileChip({ file, className }: { file: S["FileOut"]; className?: string }) {
  const [open, setOpen] = useState(false);
  const Icon = file.content_type.startsWith("image/") ? ImageIcon : /sheet|excel|csv/.test(file.content_type) ? Sheet : FileText;
  const style = cn("inline-flex h-9 max-w-64 items-center gap-2 rounded border border-edge/60 bg-panel px-2.5 text-left text-sm hover:border-edge", className);
  const body = (
    <>
      <Icon className="size-4 shrink-0 text-muted" aria-hidden />
      <span className="min-w-0 truncate">{file.filename}</span>
      <span className="num shrink-0 text-xs text-muted">{fmtSize(file.size)}</span>
    </>
  );
  if (!canPreview(file)) return <a href={fileUrl(file, true)} className={style}>{body}</a>;
  return (
    <>
      <button type="button" className={style} onClick={() => setOpen(true)}>{body}</button>
      <FilePreview file={file} open={open} onOpenChange={setOpen} />
    </>
  );
}

export function FilePreview({ file, open, onOpenChange }: { file: S["FileOut"]; open: boolean; onOpenChange: (open: boolean) => void }) {
  const url = fileUrl(file);
  return (
    <Dialog open={open} onOpenChange={onOpenChange} size="xl" title={file.filename} description={file.doc_type ? DOC_TYPE[file.doc_type] : undefined}
      footer={<a href={fileUrl(file, true)} className={buttonClass()}><Download className="size-4" aria-hidden />Download</a>}>
      {file.content_type === "application/pdf"
        ? <iframe src={url} title={file.filename} className="h-[64vh] w-full rounded-sm border border-line bg-white" />
        : <img src={url} alt={file.filename} className="mx-auto max-h-[68vh] max-w-full bg-white" />}
    </Dialog>
  );
}

export function History({ events, empty = "Nothing has happened here yet." }: { events: S["EventOut"][]; empty?: string }) {
  if (!events.length) return <p className="text-sm text-muted">{empty}</p>;
  return (
    <ol className="space-y-3">
      {events.map((e) => (
        <li key={e.id} className="flex gap-2.5">
          <ActorMark type={e.actor_type} name={e.actor_name} />
          <div className={cn("min-w-0 flex-1", e.verb === "note" && "rounded-sm bg-flag-soft px-2.5 py-1.5")}>
            <p className="whitespace-pre-wrap break-words text-sm">{e.text}</p>
            <p className="text-xs text-muted">{e.actor_name}, <Tooltip content={fmtDateTime(e.created_at)}><time dateTime={e.created_at}>{fmtAgo(e.created_at)}</time></Tooltip></p>
          </div>
        </li>
      ))}
    </ol>
  );
}

export function NoteBox({ onAdd, pending }: { onAdd: (text: string) => Promise<unknown>; pending?: boolean }) {
  const [text, setText] = useState("");
  const add = () => { const value = text.trim(); if (value) void onAdd(value).then(() => setText(""), () => {}); };
  return (
    <div className="space-y-2">
      <Textarea rows={2} value={text} aria-label="Internal note" placeholder="Add a note for your team. Customers and vendors never see it."
        onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) add(); }} />
      {text.trim() && <Button size="sm" onClick={add} loading={pending}>Add note</Button>}
    </div>
  );
}

export interface Line { label: string; amount: number }

/** Editable list of charges with a running total. Amounts are kept as typed until they parse. */
export function LinesEditor({ lines, onChange, currency, suggestions = [], disabled }: { lines: Line[]; onChange: (lines: Line[]) => void; currency: string; suggestions?: string[]; disabled?: boolean }) {
  const [typing, setTyping] = useState<{ index: number; text: string } | null>(null);
  const set = (index: number, patch: Partial<Line>) => onChange(lines.map((l, i) => (i === index ? { ...l, ...patch } : l)));
  const unused = suggestions.filter((s) => !lines.some((l) => l.label.toLowerCase() === s.toLowerCase()));
  const total = lines.reduce((sum, l) => sum + (Number.isFinite(l.amount) ? l.amount : 0), 0);
  return (
    <div>
      <ul className="space-y-2">
        {lines.map((line, i) => (
          <li key={i} className="flex gap-2">
            <Input className="min-w-0 flex-1" value={line.label} disabled={disabled} aria-label={`Charge ${i + 1}`} placeholder="Charge, e.g. Ocean freight" onChange={(e) => set(i, { label: e.target.value })} />
            <Input className="num w-28 text-right" inputMode="decimal" disabled={disabled} aria-label={`Amount for ${line.label || `charge ${i + 1}`} in ${currency}`}
              value={typing?.index === i ? typing.text : line.amount ? String(line.amount) : ""} placeholder="0"
              onChange={(e) => {
                const text = e.target.value.replace(/[^\d.,-]/g, "");
                setTyping({ index: i, text });
                const amount = Number(text.replace(/,/g, ""));
                if (Number.isFinite(amount)) set(i, { amount });
              }}
              onBlur={() => setTyping(null)} />
            <IconButton label="Remove this charge" disabled={disabled || lines.length === 1} onClick={() => { setTyping(null); onChange(lines.filter((_, j) => j !== i)); }}><Trash2 /></IconButton>
          </li>
        ))}
      </ul>
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        <Button size="sm" variant="ghost" disabled={disabled} icon={<Plus className="size-4" />} onClick={() => onChange([...lines, { label: "", amount: 0 }])}>Add a charge</Button>
        {unused.slice(0, 5).map((s) => <Button key={s} size="sm" disabled={disabled} onClick={() => onChange([...lines.filter((l) => l.label || l.amount), { label: s, amount: 0 }])}>{s}</Button>)}
      </div>
      <p className="mt-3 flex items-baseline justify-between border-t border-line pt-3">
        <span className="text-sm text-muted">Total</span>
        <span className="num font-head text-2xl font-semibold">{fmtMoney(total, currency)}</span>
      </p>
    </div>
  );
}

export function CopyButton({ text, label = "Copy link", children }: { text: string; label?: string; children?: ReactNode }) {
  const copy = () => navigator.clipboard.writeText(text).then(() => toast.success("Copied"), () => toast.error("Could not copy. Select the text and copy it by hand."));
  return children ? <Button size="sm" onClick={copy} icon={<Copy className="size-4" />}>{children}</Button> : <IconButton label={label} size="sm" onClick={copy}><Copy /></IconButton>;
}

/** For things that cannot be undone. Everything else should just happen, with an undo. */
export function Confirm({ open, onOpenChange, title, children, action, onConfirm, danger = true, pending }: { open: boolean; onOpenChange: (open: boolean) => void; title: string; children?: ReactNode; action: string; onConfirm: () => void; danger?: boolean; pending?: boolean }) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={title} size="sm"
      footer={<><Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant={danger ? "danger" : "primary"} loading={pending} onClick={onConfirm}>{action}</Button></>}>
      {children}
    </Dialog>
  );
}
