import { fileUrl, type S } from "@/api/client";
import { cn } from "@/lib/cn";
import { fmtDateTime } from "@/lib/format";
import { FileChip } from "@/ui";
import type { Evidence } from "./html-body";
import { TextBody } from "./text-body";

/** One message of a chat. Never folded away: people write five short ones where a mail would be one. */
export function ChatMessage({ message: m, evidence }: { message: S["MessageOut"]; evidence: Evidence | null }) {
  const out = m.direction === "out", who = out ? m.from_name || "Us" : m.from_name || "Them";
  return (
    <article aria-label={`${out ? "Sent by" : "From"} ${who}, ${fmtDateTime(m.sent_at)}`} className={cn("flex", out && "justify-end")}>
      <div className={cn("min-w-0 max-w-[85%] rounded-lg px-4 py-2.5 md:max-w-[70%]", out ? "rounded-br-sm bg-action-soft" : "rounded-bl-sm bg-panel")}>
        {m.body_text && <TextBody text={m.body_text} evidence={evidence} />}
        {m.files.map((f) => <div key={f.id} className="mt-2 flex max-w-full flex-wrap items-center gap-1.5">{f.content_type.startsWith("audio/") ? <audio controls preload="none" src={fileUrl(f)} className="h-9 max-w-full" aria-label={`Listen to ${f.filename}`} /> : <FileChip file={f} />}</div>)}
        <p className="num mt-1 text-xs text-muted">{fmtDateTime(m.sent_at)}</p>
      </div>
    </article>
  );
}
