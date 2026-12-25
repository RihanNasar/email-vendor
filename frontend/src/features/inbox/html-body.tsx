import { useEffect, useMemo, useRef, useState } from "react";
import { ImageOff } from "lucide-react";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { plural } from "@/lib/format";
import { Button } from "@/ui";
import { markEvidence, prepareMail } from "./html-mail";

export interface Evidence { text: string; n: number }

/** Scrolls the conversation, never the page, so a point inside a frame ends up near the top third. */
function reveal(frame: HTMLIFrameElement, mark: HTMLElement) {
  const pane = frame.closest<HTMLElement>("[data-conversation]");
  if (!pane) return;
  const y = frame.getBoundingClientRect().top + mark.getBoundingClientRect().top - pane.getBoundingClientRect().top;
  pane.scrollTo({ top: pane.scrollTop + y - pane.clientHeight / 3, behavior: "smooth" });
}

/**
 * An HTML mail in a sandboxed frame. allow-same-origin is there so this page can measure it and mark evidence;
 * without allow-scripts nothing inside can use it.
 */
export function HtmlBody({ html, files, title, evidence }: { html: string; files: S["FileOut"][]; title: string; evidence: Evidence | null }) {
  const [remote, setRemote] = useState(false);
  // File links are signed again on every refetch. Keeping the first set stops the mail reloading while it is being read.
  const [attached] = useState(files);
  const mail = useMemo(() => prepareMail(html, attached, remote), [html, attached, remote]);
  const frame = useRef<HTMLIFrameElement>(null);
  const [height, setHeight] = useState<number | null>(null);
  const [loads, setLoads] = useState(0);

  useEffect(() => {
    const doc = frame.current?.contentDocument;
    const root = doc?.getElementById("mail");
    if (!loads || !doc || !root) return;
    const fit = () => {
      // Newsletters are often 600px or wider. Shrink them to fit, as phones do, before letting them scroll sideways.
      doc.body.style.setProperty("zoom", "1");
      const page = doc.documentElement;
      const ratio = page.clientWidth / page.scrollWidth;
      if (ratio > 0 && ratio < 0.99) doc.body.style.setProperty("zoom", String(Math.max(ratio, 0.75)));
      setHeight(Math.min(Math.ceil(root.getBoundingClientRect().height) + (ratio < 0.75 ? 16 : 0), 20_000));
    };
    fit();
    const sizes = new ResizeObserver(fit);
    sizes.observe(root);
    sizes.observe(frame.current!);
    // Keys pressed after clicking into the mail should still work as shortcuts.
    const onKey = (e: KeyboardEvent) => {
      const { key, shiftKey, ctrlKey, metaKey, altKey } = e;
      if (!window.dispatchEvent(new KeyboardEvent("keydown", { key, shiftKey, ctrlKey, metaKey, altKey, cancelable: true }))) e.preventDefault();
    };
    doc.addEventListener("keydown", onKey);
    return () => { sizes.disconnect(); doc.removeEventListener("keydown", onKey); };
  }, [loads]);

  useEffect(() => {
    const doc = frame.current?.contentDocument;
    if (!loads || !doc) return;
    const mark = markEvidence(doc, evidence?.text ?? null);
    if (!mark) return;
    const timer = setTimeout(() => { if (frame.current) reveal(frame.current, mark); }, 60);
    return () => clearTimeout(timer);
  }, [loads, evidence]);

  return (
    <div>
      {mail.blockedImages > 0 && !remote && (
        <div className="mb-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">
          <span className="flex items-center gap-1.5"><ImageOff className="size-4 shrink-0" aria-hidden />{plural(mail.blockedImages, "image")} blocked, so the sender is not told you opened this</span>
          <Button size="sm" onClick={() => setRemote(true)}>Show images</Button>
        </div>
      )}
      <iframe
        ref={frame}
        title={title}
        srcDoc={mail.srcDoc}
        sandbox="allow-same-origin allow-popups allow-popups-to-escape-sandbox"
        referrerPolicy="no-referrer"
        onLoad={() => setLoads((n) => n + 1)}
        style={{ height: height ?? 160 }}
        className={cn("block w-full rounded-sm border border-line bg-white", height == null && "opacity-0")}
      />
    </div>
  );
}
