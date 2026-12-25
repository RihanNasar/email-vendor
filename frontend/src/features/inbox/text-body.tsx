import { useEffect, useRef, useState, type ReactNode } from "react";
import { cn } from "@/lib/cn";
import { findEvidence, linkify, splitQuoted } from "./text";
import type { Evidence } from "./html-body";

function Linked({ text }: { text: string }) {
  return linkify(text).map((piece, i) =>
    piece.href ? <a key={i} href={piece.href} target="_blank" rel="noopener noreferrer" className="text-action underline underline-offset-2">{piece.text}</a> : piece.text);
}

function Marked({ text, evidence }: { text: string; evidence: Evidence | null }): ReactNode {
  const mark = useRef<HTMLElement>(null);
  const found = evidence && findEvidence(text, evidence.text);
  useEffect(() => { if (evidence) mark.current?.scrollIntoView({ block: "center", behavior: "smooth" }); }, [evidence]);
  if (!found) return <Linked text={text} />;
  return (
    <>
      <Linked text={text.slice(0, found[0])} />
      <mark ref={mark} className="rounded-[1px] bg-flag/45 text-ink outline outline-2 outline-flag/45">{text.slice(...found)}</mark>
      <Linked text={text.slice(found[1])} />
    </>
  );
}

export function TextBody({ text, evidence, className }: { text: string; evidence?: Evidence | null; className?: string }) {
  const { own, quoted } = splitQuoted(text);
  const inQuote = Boolean(evidence && !findEvidence(own, evidence.text) && findEvidence(quoted, evidence.text));
  const [open, setOpen] = useState(false);
  const shown = open || inQuote;
  return (
    <div className={cn("max-w-[72ch] whitespace-pre-wrap break-words leading-relaxed [overflow-wrap:anywhere]", className)}>
      <Marked text={own} evidence={evidence ?? null} />
      {quoted && (
        <div className="mt-3">
          <button type="button" aria-expanded={shown} onClick={() => setOpen(!shown)} className="rounded-sm border border-line px-2 py-1 text-sm text-muted hover:border-edge hover:text-ink">
            {shown ? "Hide earlier messages" : "Earlier messages"}
          </button>
          {shown && <div className="mt-2 border-l-2 border-line pl-3 text-muted"><Marked text={quoted} evidence={evidence ?? null} /></div>}
        </div>
      )}
      {!text.trim() && <span className="text-muted">This message has no text.</span>}
    </div>
  );
}
