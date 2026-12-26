/** What is in the boxes: small working pieces of the app. */
import { useState, type ReactNode } from "react";
import { Check, Mail } from "lucide-react";
import { cn } from "@/lib/cn";
import { fmtMoney, plural } from "@/lib/format";
import { RouteMap } from "@/map";

export const Card = ({ children, className }: { children: ReactNode; className?: string }) => <div className={cn("rounded-lg bg-panel p-5 shadow-relief md:p-8", className)}>{children}</div>;
export const Note = ({ children }: { children: ReactNode }) => <p className="mt-5 flex items-start gap-3 rounded-md bg-sunken px-4 py-3 text-sm"><Mail className="mt-0.5 size-4 shrink-0 text-muted" aria-hidden /><span aria-live="polite">{children}</span></p>;
const range = "h-11 w-full cursor-grab accent-ink active:cursor-grabbing";

const OFFERS = [["Gulf Line", "Your contract rate, row 5 of their sheet", 4475], ["Eastwind", "Answered by email, 31 days", 4690], ["Harbour Gate", "Filled in through their link, 27 days", 4810]] as const;
export function DeskQuote() {
  const [at, setAt] = useState(0), [markup, setMarkup] = useState(12), price = Math.round((OFFERS[at][2] * (1 + markup / 100)) / 5) * 5;
  return (
    <Card>
      <div role="radiogroup" aria-label="Offers" className="divide-y divide-line">
        {OFFERS.map(([who, how, cost], i) => (
          <label key={who} className="relative flex cursor-pointer items-center gap-4 py-3.5 has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-action">
            <input type="radio" name="offer" checked={i === at} onChange={() => setAt(i)} className="absolute inset-0 cursor-pointer opacity-0" />
            <span aria-hidden className={cn("grid size-5 shrink-0 place-items-center rounded-full border", i === at ? "border-ink bg-ink text-ground" : "border-edge")}>{i === at && <Check className="size-3" strokeWidth={3} />}</span>
            <span className="min-w-0 flex-1"><span className="block font-medium">{who}</span><span className="block text-sm text-muted">{how}</span></span>
            <span className="num shrink-0 font-head text-lg md:text-xl">{fmtMoney(cost, "USD")}</span>
          </label>
        ))}
      </div>
      <label className="mt-4 block text-sm">Your markup, <span className="num font-medium">{markup}%</span><input type="range" min={0} max={30} value={markup} onChange={(e) => setMarkup(Number(e.target.value))} className={range} /></label>
      <Note>Good morning Sara, we can move 2 x 40HC from Shanghai to Jeddah for <b className="num font-medium">{fmtMoney(price, "USD")}</b>. <span className="text-muted">Waiting for your yes.</span></Note>
    </Card>
  );
}

const FIELDS = [["Route", "Shanghai to Jeddah", ["Shanghai", "Jeddah"]], ["Containers", "2 x 40HC", ["2 x 40HC"]], ["Goods", "Sofas, 18,000 kg", ["sofas", "18 tons"]], ["Terms", "FOB", ["FOB"]]] as const;
export function DeskMail() {
  const [at, setAt] = useState(0), from = FIELDS[at][2] as readonly string[];
  const w = (word: string) => <mark key={word} className={cn("rounded-sm px-0.5 text-ink transition-colors", from.includes(word) ? "bg-ink text-ground" : "bg-flag-soft")}>{word}</mark>;
  return (
    <Card className="grid gap-8 sm:grid-cols-2">
      <div><p className="font-medium">Sara, Najd Home <span className="font-normal text-muted">08:12</span></p><p className="mt-3 leading-[1.9]">Good morning, please quote {w("2 x 40HC")} of {w("sofas")} from {w("Shanghai")} to {w("Jeddah")}, about {w("18 tons")}, {w("FOB")}. Cargo is ready next week. Sara</p></div>
      <div className="divide-y divide-line">{FIELDS.map(([label, value], i) => (
        <button key={label} type="button" onClick={() => setAt(i)} onMouseEnter={() => setAt(i)} onFocus={() => setAt(i)} className="flex w-full items-center justify-between gap-4 py-2.5 text-left">
          <span className="text-muted">{label}</span><span className={cn("rounded-sm border border-dashed px-2 py-1 transition-colors", i === at ? "border-ink bg-sunken" : "border-edge")}>{value}</span>
        </button>
      ))}</div>
    </Card>
  );
}

export function DeskWhere() {
  const [at, setAt] = useState(55);
  const news = at < 4 ? "Your cargo is booked. We will write when it leaves." : at < 30 ? "Your cargo left Shanghai on 28 December. It should be in Jeddah on 22 January." : at < 70 ? "The ship is a day late. Your cargo now arrives on 23 January." : at < 98 ? "Two weeks to go. We still need the packing list, you can add it here." : "Your cargo has arrived in Jeddah. Customs is next.";
  return (
    <div>
      <RouteMap lanes={[{ key: 1, from: "Shanghai", to: "Jeddah", mode: "sea", progress: at / 100, strong: true }]} className="h-[220px] rounded-lg md:h-[300px]" inset={{ top: 46, bottom: 50, left: 70, right: 80 }} label="The usual route from Shanghai to Jeddah" />
      <input type="range" min={0} max={100} value={at} onChange={(e) => setAt(Number(e.target.value))} aria-label="How far the ship is" className={cn(range, "mt-3")} />
      <Note>{news}</Note>
      <p className="mt-3 text-sm text-muted">Departure, arrival and new dates come from the shipping line itself, when you connect it.</p>
    </div>
  );
}

const OTHERS = [["Oasis Trucks", "Runs Jebel Ali to Riyadh"], ["Harbour Gate", "Answered 19 of 22 requests, usually in 3 hours"], ["Falcon Haulage", "On time for 94% of deliveries"]] as const;
export function DeskTruck() {
  const [asked, setAsked] = useState<string[]>([]);
  return (
    <Card>
      <p className="rounded-md bg-over-soft px-4 py-3"><span className="block text-sm">Desert Haul, 06:40</span><span className="font-head text-xl text-over">“The truck broke down before the border.”</span></p>
      <ul className="mt-3 divide-y divide-line">{OTHERS.map(([who, why]) => { const on = asked.includes(who); return (
        <li key={who} className="flex items-center gap-4 py-3"><span className="min-w-0 flex-1"><span className="block font-medium">{who}</span><span className="block text-sm text-muted">{why}</span></span>
          <button type="button" aria-pressed={on} onClick={() => setAsked((a) => (on ? a.filter((x) => x !== who) : [...a, who]))} className={cn("h-10 min-w-20 rounded-full border px-4 text-sm transition-colors", on ? "border-ink bg-ink text-ground" : "border-line hover:border-ink")}>{on ? "Asked" : "Ask"}</button></li>); })}</ul>
      <Note>{asked.length ? <>{plural(asked.length, "email")} written: route, cargo and date. <span className="text-muted">Not your customer's name, not your price.</span></> : "The shipment is on hold and first on your list. Your customer sees that, not why."}</Note>
    </Card>
  );
}

export function DeskBank() {
  const [pick, setPick] = useState<number | null>(null), mails = [["accounts@gulf1ine.example", true], ["accounts@gulfline.example", false]] as const;
  return (
    <Card>
      <p className="text-muted">“Our bank account has changed. Kindly pay all open invoices to the new one.”</p>
      <div className="mt-5 grid gap-3">{mails.map(([address, fake], i) => (
        <button key={address} type="button" onClick={() => setPick(i)} className={cn("rounded-md border px-4 py-4 text-left font-ref text-md transition-colors md:text-xl", pick == null ? "border-line hover:border-ink" : fake ? "border-over bg-over-soft" : "border-line text-muted")}>
          {pick != null && fake ? <>accounts@gulf<b className="rounded-sm bg-over px-1 text-white">1</b>ine.example</> : address}
        </button>))}</div>
      <Note>{pick == null ? "Take your time. The person who wrote it hopes you will not." : <>{mails[pick][1] ? "Well spotted." : "That one is real."} A one where the L should be. {"Purser"} warns you on the mail itself, and tells you to call the number you already have.</>}</Note>
    </Card>
  );
}

export function DeskDemurrage() {
  const [day, setDay] = useState(2), free = 7, left = free - day, cost = Math.max(0, -left) * 95 * 2;
  return (
    <Card>
      <div className="flex items-end justify-between gap-4"><div><p className="text-sm text-muted">Day {day} at the port, two containers</p><p className={cn("num font-head text-[44px] leading-none md:text-[64px]", left < 0 && "text-over")}>{left < 0 ? fmtMoney(cost, "USD") : plural(left, "free day")}</p></div></div>
      <div aria-hidden className="mt-6 flex gap-1">{Array.from({ length: 14 }, (_, i) => <span key={i} className={cn("h-8 flex-1 rounded-sm transition-colors", i < day ? (i < free ? "bg-ink" : "bg-over") : i < free ? "bg-sunken" : "bg-over-soft")} />)}</div>
      <input type="range" min={0} max={14} value={day} onChange={(e) => setDay(Number(e.target.value))} aria-label="Days at the port" className={cn(range, "mt-2")} />
      <Note>{left > 3 ? "All quiet. Purser counts." : left > 0 ? `Free time ends in ${plural(left, "day")}. It is on your list, and in Slack if you like.` : left === 0 ? "Today is the last free day. Charges start tomorrow." : `Charges are running: USD 95 a day for each box. With the warning on day ${free - 3}, this would be zero.`}</Note>
    </Card>
  );
}

const BILL = [["Ocean freight", "3,680", "3,680"], ["Bunker", "420", "420"], ["Congestion surcharge", "200", "400"], ["Terminal and documents", "375", "375"]] as const;
export function DeskBill() {
  const [shown, setShown] = useState(false);
  return (
    <Card>
      <table className="num w-full [&_td]:border-t [&_td]:border-line [&_td]:py-3 [&_th]:pb-2 [&_th]:font-normal [&_th]:text-muted [&_:is(td,th)+:is(td,th)]:pl-4 [&_:is(td,th):not(:first-child)]:text-right">
        <thead><tr><th scope="col" className="text-left">Charge</th><th scope="col">Agreed</th><th scope="col">Billed</th></tr></thead>
        <tbody>{BILL.map(([a, b, c]) => <tr key={a} className={cn(b !== c && "font-medium text-over")}><td>{a}</td><td>{b}</td><td>{b === c ? c : <button type="button" onClick={() => setShown(!shown)} aria-expanded={shown} className="rounded-sm bg-over px-2.5 py-1 text-white">{c}</button>}</td></tr>)}</tbody>
      </table>
      <Note>{shown ? <>Gulf Line contract rates.xlsx, tab Surcharges, <b className="font-medium">cell B2: 200</b>. The query is written, with their bill and their own sheet attached.</> : "USD 200 more than agreed. Press the red one to see how it knows."}</Note>
    </Card>
  );
}
