/** How much may it do alone? A ship's telegraph for the eighteen agents. Follows backend/app/automation/registry.py. */
import { useRef, useState, type PointerEvent } from "react";
import { cn } from "@/lib/cn";

const CREW: { title: string; who: [string, string][] }[] = [
  { title: "Work quietly", who: [
    ["Triage", "sorts every email"], ["Rate finder", "prices from your contracts"], ["Carrier tracking", "asks the lines where cargo is"], ["Disruption watch", "spots trouble in the mail"], ["Free-time watch", "counts the days"], ["Billing", "prepares the customer's invoice"],
  ] },
  { title: "Always ask you", who: [["Rate buyer", "asks vendors for a price"], ["Price builder", "writes the quote"], ["Invoice auditor", "queries a wrong bill"], ["Payment chaser", "reminds late customers"]] },
  { title: "Ask, until you trust them", who: [
    ["Intake", "asks for what is missing"], ["Rate chaser", "reminds vendors"], ["Quote follow-up", "checks in on quiet quotes"], ["Status responder", "answers \"where is it?\""],
    ["Customer updates", "tells them before they ask"], ["Cut-off watch", "gets papers in on time"], ["Document chaser", "asks for customs papers"], ["Vendor chaser", "asks for late steps"],
  ] },
];
const ORDERS = [
  { name: "Stop", angle: -58, text: "Everyone rests. You do it all yourself, as you do now." },
  { name: "Ask me first", angle: 0, text: "They prepare, you press yes. This is how everyone starts." },
  { name: "Full ahead", angle: 58, text: "Routine mail leaves by itself, with time to undo. Prices and money still wait for you. That part of the lever is welded." },
] as const;
type Does = "rests" | "works" | "waits for you" | "sends";
const does = (group: number, order: number): Does => (order === 0 ? "rests" : group === 0 ? "works" : group === 1 || order === 1 ? "waits for you" : "sends");
const LOOK: Record<Does, string> = { rests: "border-line text-muted opacity-60", works: "border-line bg-panel", "waits for you": "border-dashed border-edge bg-panel", sends: "border-ink bg-ink text-ground" };

export function Telegraph() {
  const [at, setAt] = useState(1), dial = useRef<HTMLDivElement>(null), held = useRef(false), order = ORDERS[at];
  const turn = (e: PointerEvent) => { const r = dial.current!.getBoundingClientRect(), a = (Math.atan2(e.clientX - (r.left + r.width / 2), r.bottom - 24 - e.clientY) * 180) / Math.PI; setAt(a < -29 ? 0 : a > 29 ? 2 : 1); };
  return (
    <div className="grid items-center gap-x-16 gap-y-12 lg:grid-cols-[380px_minmax(0,1fr)]">
      <div>
        <div ref={dial} className="relative mx-auto aspect-[2/1.16] w-full max-w-[380px] cursor-grab touch-none select-none active:cursor-grabbing" onPointerDown={(e) => { held.current = true; e.currentTarget.setPointerCapture(e.pointerId); turn(e); }} onPointerMove={(e) => { if (held.current) turn(e); }} onPointerUp={() => { held.current = false; }} onPointerCancel={() => { held.current = false; }}>
          <svg viewBox="-190 -190 380 220" className="absolute inset-0 size-full overflow-visible" aria-hidden>
            <path d="M-180 0 A180 180 0 0 1 180 0 Z" className="fill-panel" style={{ filter: "drop-shadow(0 16px 26px rgb(74 66 52 / 0.16))" }} />
            {[-29, 29].map((a) => <line key={a} x1="0" y1="-62" x2="0" y2="-180" transform={`rotate(${a})`} className="stroke-line" />)}
            {ORDERS.map((o, i) => <text key={o.name} transform={`rotate(${o.angle}) translate(0 -138)`} textAnchor="middle" className={cn("font-head text-[19px] transition-[fill]", i === at ? "fill-ink" : "fill-muted")}>{o.name}</text>)}
            <g className="transition-transform duration-500 ease-[cubic-bezier(.3,1.5,.5,1)]" style={{ transform: `rotate(${order.angle}deg)` }}><rect x="-5" y="-116" width="10" height="120" rx="5" className="fill-ink" /><circle cy="-108" r="13" className="fill-ink" /></g>
            <circle r="26" className="fill-ink" /><circle r="9" className="fill-panel" />
          </svg>
        </div>
        <div role="radiogroup" aria-label="How much the agents may do alone" className="mt-8 flex justify-center gap-1">{ORDERS.map((o, i) => <label key={o.name} className={cn("relative cursor-pointer rounded-full px-4 py-2 has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-action", i === at ? "bg-ink text-ground" : "text-muted hover:text-ink")}><input type="radio" name="order" checked={i === at} onChange={() => setAt(i)} className="absolute inset-0 cursor-pointer opacity-0" />{o.name}</label>)}</div>
        <p aria-live="polite" className="mx-auto mt-5 min-h-[5.5rem] max-w-[36ch] text-center text-lg text-muted">{order.text}</p>
      </div>
      <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3 md:gap-3 xl:grid-cols-4">
        {CREW.flatMap((g, group) => g.who.map(([name, what], i) => { const d = does(group, at); return (
          <li key={name} className={cn("rounded-md border p-3 transition-all duration-300 md:p-4", LOOK[d])} style={{ transitionDelay: `${(group * 5 + i) * 22}ms` }}>
            <span className="block font-medium leading-snug">{name}</span><span className={cn("block text-sm leading-snug", d === "sends" ? "text-ground/70" : "text-muted")}>{what}</span><span className="mt-2 block text-sm">{d}</span>
          </li>); }))}
      </ul>
    </div>
  );
}
