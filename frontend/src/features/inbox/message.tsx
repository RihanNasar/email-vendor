import { useState } from "react";
import { Paperclip } from "lucide-react";
import { fileUrl, type S } from "@/api/client";
import { showAddress, showAddresses } from "@/lib/address";
import { cn } from "@/lib/cn";
import { fmtAgo, fmtDateTime, fmtWhen } from "@/lib/format";
import { DOC_TYPE } from "@/lib/labels";
import { FileChip, Tooltip, TrustBox } from "@/ui";
import { HtmlBody, type Evidence } from "./html-body";
import { TextBody } from "./text-body";

export function Message({ message, startOpen, evidence }: { message: S["MessageOut"]; startOpen: boolean; evidence: Evidence | null }) {
  const [open, setOpen] = useState(startOpen);
  const [shownFor, setShownFor] = useState(evidence?.n);
  if (evidence && evidence.n !== shownFor) { setShownFor(evidence.n); setOpen(true); }

  const out = message.direction === "out";
  const name = message.from_name || showAddress(message.from_email);
  const attached = message.files.filter((f) => !f.inline);
  const to = showAddresses(message.to_emails);

  if (!open)
    return (
      <button type="button" onClick={() => setOpen(true)} aria-expanded={false}
        className={cn("flex h-11 w-full items-center gap-3 rounded-md px-4 text-left", out ? "bg-panel hover:bg-sunken" : "border border-line hover:bg-panel")}>
        <span className="max-w-[38%] shrink-0 truncate text-sm font-medium">{name}</span>
        <span className="min-w-0 flex-1 truncate text-sm text-muted">{message.body_text.replace(/\s+/g, " ").slice(0, 200)}</span>
        {attached.length > 0 && <Paperclip className="size-3.5 shrink-0 text-muted" aria-label="Has attachments" />}
        <span className="num shrink-0 text-xs text-muted">{fmtWhen(message.sent_at)}</span>
      </button>
    );

  return (
    <article className={cn(out ? "rounded-md bg-panel" : "border-b border-line last:border-b-0")} aria-label={`${out ? "Sent by" : "From"} ${name}, ${fmtDateTime(message.sent_at)}`}>
      <header className={cn("relative flex items-start gap-3 pt-3", out && "px-4")}>
        <div className="min-w-0 flex-1">
          <p className="flex flex-wrap items-baseline gap-x-2">
            <span className="text-md font-semibold">{name}</span>
            {/* Always the real address: the display name is whatever the sender typed. */}
            {message.from_name && <span className="min-w-0 break-all text-sm text-muted">{showAddress(message.from_email)}</span>}
          </p>
          <p className="truncate text-sm text-muted" title={[to, ...message.cc_emails].join(", ")}>
            to {to}{message.cc_emails.length > 0 && `, cc ${message.cc_emails.join(", ")}`}
          </p>
        </div>
        <button type="button" onClick={() => setOpen(false)} aria-expanded className="num shrink-0 rounded-sm text-sm text-muted hover:text-ink">
          <Tooltip content={`${fmtDateTime(message.sent_at)}. Click to fold.`}><time dateTime={message.sent_at}>{fmtAgo(message.sent_at)}</time></Tooltip>
        </button>
      </header>
      <div className={cn("pb-5 pt-3", out && "px-4")}>
        {message.body_html
          ? <HtmlBody html={message.body_html} files={message.files} title={`Message from ${name}`} evidence={evidence} />
          : <TextBody text={message.body_text} evidence={evidence} />}
        {attached.length > 0 && (
          <ul className="mt-4 flex flex-wrap gap-2 border-t border-line pt-3" aria-label="Attachments">
            {attached.map((f) => (
              <li key={f.id} className="flex max-w-full flex-wrap items-center gap-1.5">
                <FileChip file={f} />
                {f.content_type.startsWith("audio/") && <audio controls preload="none" src={fileUrl(f)} className="h-9 max-w-full" aria-label={`Listen to ${f.filename}`} />}
                {f.doc_type && f.doc_type !== "other" && <TrustBox trust="unverified" className="text-xs" title="AI thinks this is what the file is">{DOC_TYPE[f.doc_type]}</TrustBox>}
              </li>
            ))}
          </ul>
        )}
      </div>
    </article>
  );
}
