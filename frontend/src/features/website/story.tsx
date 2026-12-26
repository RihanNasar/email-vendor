/** One request from the first email to the checked bill. Made of the app's own pieces, with made-up names. */
import { useState, type ReactNode } from "react";
import { Check, ShieldAlert } from "lucide-react";
import { cn } from "@/lib/cn";
import { RouteMap } from "@/map";

const Sheet = ({ children, className }: { children: ReactNode; className?: string }) => <div className={cn("rounded-lg bg-panel p-6 shadow-relief md:p-8", className)}>{children}</div>;
const Line = ({ label, value }: { label: ReactNode; value: ReactNode }) => <div className="flex items-baseline justify-between gap-6 border-b border-line py-2.5 last:border-b-0"><span className="min-w-0">{label}</span><span className="num shrink-0">{value}</span></div>;
const Read = ({ children }: { children: ReactNode }) => <mark className="rounded-sm bg-flag-soft px-0.5 text-ink">{children}</mark>;

function Email() {
  return (
    <div className="grid items-start gap-6 lg:grid-cols-2">
      <div className="px-1 md:p-6">
        <p className="font-medium">Sara, Najd Home <span className="font-normal text-muted">08:12</span></p>
        <p className="mt-4 leading-relaxed">Good morning,<br /><br />please quote <Read>2 x 40HC</Read> of <Read>sofas</Read> from <Read>Shanghai</Read> to <Read>Jeddah</Read>, about <Read>18 tons</Read>, <Read>FOB</Read>. Cargo is ready next week.<br /><br />Sara</p>
      </div>
      <Sheet>
        <p className="font-head text-xl">Read and filled in</p>
        <div className="mt-3">{[["Route", "Shanghai to Jeddah"], ["Containers", "2 x 40HC"], ["Goods", "Sofas, 18,000 kg"], ["Terms", "FOB"]].map(([a, b]) => <Line key={a} label={a} value={<span className="rounded-sm border border-dashed border-edge px-2 py-0.5">{b}</span>} />)}</div>
        <p className="mt-4 text-sm text-muted">A dashed box marks what software read and nobody has checked. In the app, one click shows the words it came from.</p>
      </Sheet>
    </div>
  );
}

function Quote() {
  return (
    <Sheet className="mx-auto max-w-3xl">
      <p className="font-head text-xl">Three ways to move it</p>
      <div className="mt-3 divide-y divide-line">
        {([["Gulf Line", "Your contract rate, row 5 of their sheet", "USD 4,475", true], ["Eastwind", "Answered by email, 31 days", "USD 4,690", false], ["Harbour Gate", "Filled in through their link, 27 days", "USD 4,810", false]] as const).map(([who, how, price, best]) => (
          <div key={who} className="flex flex-wrap items-center gap-x-6 gap-y-2 py-4">
            <div className="min-w-0 flex-1 basis-48"><p className="font-medium">{who}</p><p className="text-sm text-muted">{how}</p></div>
            <span className="num font-head text-xl">{price}</span>
            <span className={cn("rounded-full px-4 py-1.5 text-sm", best ? "bg-ink text-ground" : "border border-line")}>{best ? "Chosen" : "Use this"}</span>
          </div>
        ))}
      </div>
      <p className="mt-4 text-muted">Your markup goes on top and the email to Sara is written. It waits for your yes.</p>
    </Sheet>
  );
}

function Move() {
  // On a wide screen a card lies on the left of the map, so the route keeps to the right of it.
  const [wide] = useState(() => window.matchMedia("(min-width: 768px)").matches);
  return (
    <div className="relative">
      <RouteMap lanes={[{ key: 1, from: "Shanghai", to: "Jeddah", mode: "sea", progress: 0.55, strong: true }]} className="h-[260px] rounded-lg md:h-[420px]" inset={{ top: 50, bottom: 60, left: wide ? 390 : 70, right: 80 }} label="The usual route from Shanghai to Jeddah" />
      <Sheet className="mt-4 md:absolute md:bottom-6 md:left-6 md:mt-0 md:w-80 md:p-6">
        <p className="text-sm text-muted">Arrives</p><p className="num font-head text-2xl">22 January</p>
        <div className="mt-3 text-sm"><Line label="Shipping instructions" value={<Check className="size-4" aria-label="Done" />} /><Line label="Verified weight" value={<Check className="size-4" aria-label="Done" />} /><Line label="Packing list" value={<span className="text-flag-text">Asked for</span>} /></div>
      </Sheet>
    </div>
  );
}

function Bill() {
  return (
    <Sheet className="mx-auto max-w-3xl">
      <div className="flex flex-wrap items-baseline justify-between gap-3"><p className="font-head text-xl text-over">USD 200 more than agreed</p><span className="flex items-center gap-1.5 text-sm text-muted"><ShieldAlert className="size-4" aria-hidden />Not paid yet</span></div>
      <div className="mt-4">
        <table className="num w-full [&_td]:border-t [&_td]:border-line [&_td]:py-2.5 [&_th]:pb-2 [&_th]:font-normal [&_th]:text-muted [&_:is(td,th)+:is(td,th)]:pl-4 [&_:is(td,th):not(:first-child)]:text-right">
          <thead><tr><th scope="col" className="text-left">Charge</th><th scope="col">Agreed</th><th scope="col">Billed</th></tr></thead>
          <tbody>{([["Ocean freight", "3,680", "3,680"], ["Bunker", "420", "420"], ["Congestion surcharge", "200", "400"], ["Terminal and documents", "375", "375"]] as const).map(([a, b, c]) => <tr key={a} className={cn(b !== c && "font-medium text-over")}><td>{a}</td><td>{b}</td><td>{c}</td></tr>)}</tbody>
        </table>
      </div>
      <dl className="mt-5 grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1 text-sm [&_dt]:text-muted"><dt>Their bill</dt><dd>“Congestion surcharge 400.00”</dd><dt>Their rates</dt><dd>Gulf Line contract rates.xlsx, Surcharges, cell B2</dd></dl>
      <p className="mt-5 text-muted">The question to the carrier is written, with both papers attached.</p>
    </Sheet>
  );
}

function Trouble() {
  return (
    <div className="mx-auto max-w-3xl">
      <div className="rounded-lg bg-over-soft p-6 md:p-8">
        <p className="text-sm">From their email, 06:40</p>
        <p className="mt-1 font-head text-2xl text-over">“The truck broke down before the border.”</p>
        <p className="mt-2">S-1028, Jebel Ali to Riyadh, is on hold and first on your list. The customer sees that, not why.</p>
      </div>
      <Sheet className="mt-4">
        <p className="font-head text-xl">Who could take over</p>
        <div className="mt-2">{[["Oasis Trucks", "Runs Jebel Ali to Riyadh"], ["Harbour Gate", "Answered 19 of 22 requests, usually in 3 hours"]].map(([who, why]) => <Line key={who} label={<><span className="font-medium">{who}</span><span className="block text-sm text-muted">{why}</span></>} value={<span className="rounded-full border border-line px-4 py-1.5 text-sm">Ask</span>} />)}</div>
        <p className="mt-4 text-muted">They get the route, the cargo and the date. Not your customer, not your price.</p>
      </Sheet>
    </div>
  );
}

const STEPS = [
  { title: "A request comes in", text: "Read, sorted and turned into a quote you only have to check.", view: <Email /> },
  { title: "You choose the price", text: "Your contract rates and your vendors' answers, side by side.", view: <Quote /> },
  { title: "The cargo moves", text: "Cut-offs, documents and free time are watched. The shipping line itself reports departure and arrival.", view: <Move /> },
  { title: "Something breaks", text: "It is noticed in the mail, and there is a plan B to approve.", view: <Trouble /> },
  { title: "The bill is checked", text: "Line by line against what was agreed, before anyone pays.", view: <Bill /> },
];

export function Story() {
  const [at, setAt] = useState(0);
  return (
    <div>
      <div role="tablist" aria-label="One request, start to finish" className="grid gap-x-6 gap-y-0 md:grid-cols-5">
        {STEPS.map((s, i) => (
          <button key={s.title} type="button" role="tab" id={`step-${i}`} aria-selected={i === at} aria-controls="step-view" tabIndex={i === at ? 0 : -1} onClick={() => setAt(i)}
            onKeyDown={(e) => { const to = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : null; if (to == null || !STEPS[to]) return; setAt(to); document.getElementById(`step-${to}`)?.focus(); }}
            className={cn("flex flex-col items-start border-t py-4 text-left transition-colors md:py-5", i === at ? "border-ink" : "border-line text-muted hover:text-ink")}>
            <span className="block text-lg">{s.title}</span>
            <span className={cn("mt-1 text-base text-muted md:block", i !== at && "hidden")}>{s.text}</span>
          </button>
        ))}
      </div>
      <div id="step-view" role="tabpanel" aria-labelledby={`step-${at}`} className="mt-8 md:mt-10 md:min-h-[480px]">{STEPS[at].view}</div>
      <p className="mt-6 text-sm text-muted">An example. The companies and prices are made up.</p>
    </div>
  );
}
