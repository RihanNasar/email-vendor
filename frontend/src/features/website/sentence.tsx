/** The menu on a phone: the sentence of the head, grown to the whole screen. Its dark words are the places, and each carries a
    small working thing. Tap a word, or slide a finger over the text and let go on one. */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { cn } from "@/lib/cn";
import { NAME } from "@/lib/brand";
import type { Place } from "./head";

const PORT = import.meta.glob<string>("./scenes/port-small.webp", { eager: true, import: "default", query: "?url" })["./scenes/port-small.webp"];

/** The time where the reader is. */
function Clock({ on }: { on: boolean }) {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => { if (!on) return; const tick = () => setNow(new Date()); tick(); const t = setInterval(tick, 1000); return () => clearInterval(t); }, [on]);
  const hand = (turn: number, y: number, w: number, className = "stroke-ink") => <path d={`M20 20V${y}`} strokeWidth={w} strokeLinecap="round" className={className} transform={`rotate(${turn} 20 20)`} />;
  const m = now.getMinutes(), s = now.getSeconds();
  return <span className="bit w-[0.86em]"><svg viewBox="0 0 40 40" className="size-full">{hand((now.getHours() % 12) * 30 + m / 2, 11, 3)}{hand(m * 6 + s / 10, 7, 2.2)}{hand(s * 6, 6, 1.2, "stroke-over")}</svg></span>;
}

const BITS = {
  job: <span className="bit w-[2em]"><i className="bit-route" /><i className="bit-ship" /></span>,
  box: <span className="bit w-[1.35em]"><i className="bit-box" /></span>,
  bill: <span className="bit w-[1.1em]"><i className="bit-line top-[26%]" /><i className="bit-line top-[46%] bg-over" /><i className="bit-line top-[66%]" /></span>,
  lever: <span className="bit w-[1.5em]"><i className="bit-lever" /></span>,
  plug: <span className="bit w-[1.5em]"><i className="bit-ring left-[17%]" /><i className="bit-ring bit-ring-b right-[17%]" /></span>,
};

export function Sentence({ places, here, open, price, onGo }: { places: Place[]; here: string; open: boolean; price?: string; onGo: () => void }) {
  const text = useRef<HTMLParagraphElement>(null), from = useRef<string | null>(null), [at, setAt] = useState<string | null>(null);
  const place = places.find((p) => p.id === at);
  let n = 0;
  // Every word comes in on its own, in the order it is read.
  const words = (s: string) => s && s.split(" ").map((w, i) => <span key={i}>{i > 0 && " "}<span className="word" style={{ "--n": n++ } as React.CSSProperties}>{w}</span></span>);
  const go = (id: string, name: string, bit?: ReactNode, label?: string) => {
    // The last word and its little thing stay on one line.
    const cut = name.lastIndexOf(" "), first = name.slice(0, Math.max(cut, 0)), last = name.slice(cut + 1);
    return <a aria-label={label} href={`#${id}`} data-go={id} draggable={false} onClick={onGo} aria-current={id === here ? "location" : undefined} className={cn("say", at === id && "is-at", at && at !== id && "is-off")}>
      {words(first)}{first && " "}<span className="whitespace-nowrap">{words(last)}{bit && <>{" "}<span aria-hidden className="word" style={{ "--n": n++ } as React.CSSProperties}>{bit}</span></>}</span>
    </a>;
  };
  const under = (e: React.PointerEvent) => document.elementFromPoint(e.clientX, e.clientY)?.closest<HTMLElement>("[data-go]")?.dataset.go ?? null;
  const pick = (id: string | null) => { if (id === at) return; if (id && from.current !== null) navigator.vibrate?.(6); setAt(id); };
  const let_go = (e: React.PointerEvent) => {
    const id = under(e);
    // On the word it started on, the tap itself follows the link.
    if (from.current !== null && id && id !== from.current) text.current!.querySelector<HTMLElement>(`[data-go="${id}"]`)!.click();
    from.current = null; setAt(null);
  };
  return (
    <nav aria-label="Menu" className="flex flex-1 flex-col justify-center py-4">
      <p ref={text} className={cn("sentence", open && "is-open", at && "is-read")}
        onPointerDown={(e) => { const id = under(e); from.current = id ?? ""; (e.target as HTMLElement).releasePointerCapture?.(e.pointerId); pick(id); }}
        onPointerMove={(e) => { if (from.current !== null) pick(under(e)); }} onPointerUp={let_go} onPointerCancel={() => { from.current = null; setAt(null); }}>
        <span className="sentence-name">{NAME}</span>{" "}<span aria-hidden className="word" style={{ "--n": n++ } as React.CSSProperties}><span className="bit w-[1.9em]"><img src={PORT} alt="" className="bit-port" draggable={false} /></span></span>{" "}
        {words("minds")} {go("day", "your day", <Clock on={open} />)}{words(", carries")} {go("voyage", "one job", BITS.job)} {words("from hello to paid and")} {go("help", "helps", BITS.box)} {words("when it goes wrong. It has")} {go("features", "all these features")}{words(",")} {go("play", "a game", BITS.bill)}{words(", and")} {go("crew", "you decide", BITS.lever)}{words(". It")} {go("connects", "connects", BITS.plug)} {words("to what you use")}{price && <>{words(",")} {go("pricing", "from", <span className="bit bit-price num"><span>{price}</span></span>, `Prices from ${price}`)}</>}{words(".")} {go("ask", "Questions?")}
      </p>
      <p aria-hidden className="mt-6 h-6 text-md text-muted">{place ? <><span className="text-ink">{place.label}</span>. {place.short}</> : "Tap a word, or slide over the text"}</p>
    </nav>
  );
}
