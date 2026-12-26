/** Find the wrong line before you pay. Another bill each time, so knowing the trick does not help. */
import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/cn";
import { NAME } from "@/lib/brand";
import { Button } from "@/ui";

const LINES: [string, number][] = [["Ocean freight 40HC", 1850], ["Bunker adjustment", 210], ["Terminal handling, origin", 165], ["Terminal handling, destination", 180], ["Documentation", 45], ["Congestion surcharge", 100], ["Seal fee", 12], ["ISPS security", 14], ["Telex release", 35], ["Customs manifest", 30]];
const deal = (last?: number) => { let wrong = Math.floor(Math.random() * LINES.length); if (wrong === last) wrong = (wrong + 3) % LINES.length; const by = LINES[wrong][1] > 100 ? 40 + 10 * Math.floor(Math.random() * 6) : 5 + 5 * Math.floor(Math.random() * 3); return { wrong, by }; };
const clock = () => performance.now();
const money = (n: number) => n.toLocaleString("en-US");

export function Game() {
  const [round, setRound] = useState(() => deal()), [state, setState] = useState<"ready" | "on" | "done">("ready"), [missed, setMissed] = useState<number[]>([]), [time, setTime] = useState(0), began = useRef(0);
  useEffect(() => { if (state !== "on") return; const t = setInterval(() => setTime((clock() - began.current) / 1000), 100); return () => clearInterval(t); }, [state]);
  const start = () => { setRound((r) => deal(state === "ready" ? undefined : r.wrong)); setMissed([]); setTime(0); began.current = clock(); setState("on"); };
  const guess = (i: number) => { if (state !== "on") return; if (i !== round.wrong) return setMissed((m) => [...new Set([...m, i])]); setTime((clock() - began.current) / 1000); setState("done"); };
  const over = state === "done", paper = "rounded-lg bg-panel p-5 shadow-relief md:p-7";
  return (
    <div>
      <div className="mb-6 flex min-h-14 flex-wrap items-center justify-between gap-x-8 gap-y-3" aria-live="polite">
        {state === "ready" ? <p className="max-w-[52ch] text-lg text-muted">Left, what you agreed. Right, what they billed. One line is off. Go.</p>
          : over ? <p className="max-w-[60ch] text-lg"><b className="num font-medium">{time.toFixed(1)} seconds</b>{missed.length > 0 && `, and ${missed.length} wrong ${missed.length === 1 ? "guess" : "guesses"}`}. That was one short bill. {NAME} reads every line of every bill as it comes in, and never gets bored.</p>
          : <p className="num font-head text-[34px] leading-none">{time.toFixed(1)}</p>}
        {state !== "on" && <Button variant="primary" size="lg" onClick={start}>{over ? "Another one" : "Start the clock"}</Button>}
      </div>
      <div className={cn("grid gap-4 transition-[filter,opacity] duration-300 md:grid-cols-2 md:gap-6", state === "ready" && "pointer-events-none select-none opacity-60 blur-[5px]")} aria-hidden={state === "ready"}>
        <div className={cn(paper, "max-md:py-3")}><p className="mb-2 font-head text-xl">Agreed</p><ul>{LINES.map(([label, n]) => <li key={label} className="flex min-h-11 items-center justify-between gap-4 border-t border-line text-sm md:text-base"><span>{label}</span><span className="num">{money(n)}</span></li>)}</ul></div>
        <div className={cn(paper, "max-md:py-3")}><p className="mb-2 font-head text-xl">Billed</p><ul>{LINES.map(([label, n], i) => { const wrong = i === round.wrong, no = missed.includes(i); return (
          <li key={label} className="border-t border-line"><button type="button" disabled={state !== "on" || no} onClick={() => guess(i)} className={cn("-mx-3 flex min-h-11 w-[calc(100%+1.5rem)] items-center justify-between gap-4 rounded px-3 text-left text-sm transition-colors md:text-base", state === "on" && !no && "hover:bg-sunken", no && "text-muted line-through", over && wrong && "bg-over text-white")}><span>{label}</span><span className="num">{money(n + (wrong ? round.by : 0))}</span></button></li>); })}</ul></div>
      </div>
    </div>
  );
}
