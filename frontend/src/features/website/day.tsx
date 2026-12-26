/** One day at the desk. Turn the clock and see who did what: it, or you. */
import { useState } from "react";
import { cn } from "@/lib/cn";
import { NAME } from "@/lib/brand";
import { plural } from "@/lib/format";

const DAY: [number, string, "it" | "you", string?][] = [
  [400, "Desert Haul writes that a truck broke down. Shipment put on hold.", "it"], [402, "Ask three other truckers?", "you", "Three emails are written"],
  [425, "Maersk reports a departure. Arrival moved by one day.", "it"], [492, "Najd Home asks for a price. The quote is started.", "it"],
  [493, "Send the quote for USD 4,475?", "you", "Your contract rate plus your markup"], [570, "Eight carrier bills read, line by line.", "it"],
  [571, "One is USD 200 too high. Send the query?", "you", "With their own rate sheet attached"], [660, "Free time ends in three days. Slack knows.", "it"],
  [765, "Two missing packing lists asked for again.", "you", "Or let the agent do this alone"], [860, "\"Our bank changed.\" The address is not theirs.", "you", "Call the number you already have"],
  [960, "Papers compared with the shipment. All the same.", "it"], [1005, "Tell four customers where their cargo is?", "you", "Four updates are written"],
];
const clock = (m: number) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;

export function Day() {
  const [now, setNow] = useState(585), past = DAY.filter(([at]) => at <= now), sun = (now - 360) / 720;
  const side = (who: "it" | "you", title: string) => {
    const mine = past.filter((e) => e[2] === who).reverse();
    return (
      <section className={cn("min-h-[340px] rounded-lg p-5 md:p-7", who === "you" ? "bg-panel shadow-relief" : "bg-sunken")}>
        <h3 className="flex items-baseline justify-between text-xl">{title}<span className="num text-base text-muted">{mine.length}</span></h3>
        <ul className="mt-3">{mine.slice(0, 5).map(([at, text, , note]) => (
          <li key={at} className="unbox flex gap-4 border-t border-line py-3"><span className="num w-11 shrink-0 text-muted">{clock(at)}</span><span className="min-w-0"><span className={cn("block", who === "you" && "font-medium")}>{text}</span>{note && <span className="block text-sm text-muted">{note}</span>}</span></li>
        ))}{!mine.length && <li className="border-t border-line py-3 text-muted">Nothing yet. Have your coffee.</li>}</ul>
      </section>
    );
  };
  return (
    <div>
      <div className="mb-7 grid items-center gap-x-10 gap-y-2 md:grid-cols-[auto_minmax(0,1fr)]">
        <p className="num font-head text-[56px] leading-none md:text-[84px]" aria-hidden>{clock(now)}</p>
        <div>
          <svg viewBox="0 0 600 84" className="w-full overflow-visible" aria-hidden><path d="M0 78 Q300 -58 600 78" fill="none" className="stroke-edge/60" strokeDasharray="3 6" /><line x1="0" x2="600" y1="80" y2="80" className="stroke-line" /><circle cx={600 * sun} cy={78 - 2 * sun * (1 - sun) * 136} r="11" className="fill-ink" /></svg>
          <input type="range" min={360} max={1080} step={5} value={now} onChange={(e) => setNow(Number(e.target.value))} aria-label="Time of day" aria-valuetext={clock(now)} className="h-11 w-full cursor-grab accent-ink active:cursor-grabbing" />
        </div>
      </div>
      <div className="grid gap-4 md:grid-cols-2 md:gap-6">{side("it", `${NAME} did`)}{side("you", "Waits for your yes")}</div>
      <p className="mt-5 text-muted" aria-live="polite">{now >= 1075 ? `Six o'clock. You said yes ${plural(past.filter((e) => e[2] === "you").length, "time")}, and that was the paperwork.` : "An example day. Drag the time."}</p>
    </div>
  );
}
