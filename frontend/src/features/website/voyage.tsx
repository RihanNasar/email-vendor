/** One job from the first hello to the money. Push the ship along. Every stop is something the app does today. */
import { useState } from "react";
import { cn } from "@/lib/cn";

const STOPS: { name: string; comes: string; says: string; ready: string; you: string }[] = [
  { name: "Hello", comes: "WhatsApp, 07:52", says: "Hi, need rate 1x40HC Shanghai to Jeddah, tiles, ready next week", ready: "A quote is started, with every detail filled in from the chat.", you: "Nothing yet" },
  { name: "Rates", comes: "Your contracts, and three vendors", says: "USD 1,850 all in, 27 days", ready: "Offers stand side by side, whether they came by email, WhatsApp or link.", you: "Pick one" },
  { name: "Quote", comes: "The customer, 11:20", says: "Accepted", ready: "The price went out with your markup. Their yes makes it a shipment.", you: "Said yes to the price" },
  { name: "Booking", comes: "The carrier's confirmation", says: "SI cut-off 3 Feb, 17:00", ready: "Cut-offs are read from it, and the customer is asked in time.", you: "Nothing" },
  { name: "At sea", comes: "The shipping line", says: "ETA moved from 22 to 25 February", ready: "The date is changed, and the customer hears it before they ask.", you: "Nothing" },
  { name: "Arrival", comes: "The calendar", says: "Free time ends in 3 days", ready: "It is first on your list, before it costs anything.", you: "Call the trucker" },
  { name: "Their bill", comes: "Gulf Line, invoice GL-8841", says: "Storage, USD 180", ready: "Held against what you agreed. This line is new, so you are asked.", you: "Approve or query it" },
  { name: "Your invoice", comes: "The delivery", says: "Delivered, 27 February", ready: "Your invoice is ready, and the USD 180 nobody would have charged on is pointed out.", you: "Send it" },
  { name: "Paid", comes: "Thirty days later", says: "Nothing", ready: "So a friendly reminder is written. When the money is in, you see what the job really made.", you: "Count it" },
];

export function Voyage() {
  const [at, setAt] = useState(0), stop = STOPS[at], last = STOPS.length - 1;
  return (
    <div>
      <div className="relative pt-14">
        <div aria-hidden className="absolute inset-x-[5.55%] top-[70px] h-px bg-edge/50" />
        <div aria-hidden className="absolute left-[5.55%] top-[70px] h-px bg-ink transition-[width] duration-500 ease-in-out" style={{ width: `${(at / last) * 88.9}%` }} />
        <svg aria-hidden viewBox="0 0 64 34" className="absolute top-3 w-14 -translate-x-1/2 transition-[left] duration-500 ease-in-out md:top-0 md:w-20" style={{ left: `${5.55 + (at / last) * 88.9}%` }}>
          <path d="M3 22h58l-6 10H10z" className="fill-ink" />
          {[12, 21, 30, 39].map((x, i) => <rect key={x} x={x} y={i % 2 ? 9 : 14} width="8" height={i % 2 ? 12 : 7} rx="1" className="fill-edge" />)}
          <rect x="49" y="6" width="6" height="15" rx="1" className="fill-ink" />
        </svg>
        <div role="radiogroup" aria-label="Where the job is" className="relative grid grid-cols-9">
          {STOPS.map((s, i) => (
            <label key={s.name} className="relative flex cursor-pointer flex-col items-center gap-3 pt-2.5 has-[:focus-visible]:rounded has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-action">
              <input type="radio" name="stop" checked={i === at} onChange={() => setAt(i)} aria-label={s.name} className="absolute inset-0 cursor-pointer opacity-0" />
              <span aria-hidden className={cn("size-3 rounded-full border-2 transition-colors", i <= at ? "border-ink bg-ink" : "border-edge bg-ground")} />
              <span aria-hidden className={cn("hidden text-center text-sm leading-tight transition-colors md:block md:text-base", i === at ? "text-ink" : "text-muted")}>{s.name}</span>
            </label>
          ))}
        </div>
      </div>
      <div aria-live="polite" className="mt-10 grid min-h-[300px] gap-x-16 gap-y-8 md:mt-14 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div key={`in${at}`} className="unbox self-start rounded-lg bg-panel p-5 shadow-relief md:p-8"><p className="text-sm text-muted">{stop.comes}</p><p className="mt-2 font-head text-[24px] leading-[1.2] md:text-[32px]">“{stop.says}”</p></div>
        <div key={`out${at}`} className="unbox"><h3 className="text-[26px] md:hidden">{stop.name}</h3><p className="max-w-[30ch] font-head text-[24px] leading-[1.25] max-md:mt-2 md:text-[32px]">{stop.ready}</p><p className="mt-5 text-lg text-muted">You: <span className="text-ink">{stop.you}</span></p>
          <button type="button" onClick={() => setAt(at === last ? 0 : at + 1)} className="mt-6 h-11 rounded-full border border-ink px-6 transition-colors hover:bg-ink hover:text-ground">{at === last ? "Start again" : "Next stop"}</button></div>
      </div>
    </div>
  );
}
