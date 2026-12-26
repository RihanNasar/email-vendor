/** Say what you use, and it says what happens. Only what there is a connection for in Settings today. */
import { useState } from "react";
import { Check, Plus } from "lucide-react";
import { cn } from "@/lib/cn";
import { NAME } from "@/lib/brand";

const LINES = ["Maersk", "Hapag-Lloyd", "CMA CGM"];
const HAVE = ["Gmail", "WhatsApp", "Excel", ...LINES, "CargoWise", "SAP S/4HANA", "Our own system", "EDI", "Slack"];
const and = (x: string[]) => (x.length < 2 ? (x[0] ?? "") : `${x.slice(0, -1).join(", ")} and ${x.at(-1)}`);

function story(on: string[]): [string, string][] {
  const has = (x: string) => on.includes(x), lines = LINES.filter(has), out: [string, string][] = [];
  if (has("Gmail")) out.push(["Your mailbox", "stays where it is. Requests, offers and bills are read from it, and answers leave from it."]);
  if (has("WhatsApp")) out.push(["WhatsApp", "messages sit next to your email. Voice notes are written out, and you answer from the same place."]);
  if (has("Excel")) out.push(["Your Excel sheet", "is read as it is, and handed back up to date whenever you want it."]);
  if (has("CargoWise")) out.push(["CargoWise", "sends the shipment over, and gets every step and new date back."]);
  if (lines.length) out.push([and(lines), `${lines.length > 1 ? "report" : "reports"} when the cargo leaves and arrives. Nobody looks it up.`]);
  if (has("EDI")) out.push(["EDI invoices", "are opened, split up and checked, X12 and EDIFACT alike."]);
  if (has("SAP S/4HANA")) out.push(["SAP", "gets the bills you approved. Parked, and each one once."]);
  if (has("Our own system")) out.push(["Your own system", "hears about every change, and can write back with a key."]);
  if (has("Slack")) out.push(["Slack", "stays silent, until something needs a person."]);
  return out;
}

export function Connects() {
  const [on, setOn] = useState<string[]>(["Gmail", "WhatsApp", "Excel"]), lines = story(on);
  return (
    <div>
      <div role="group" aria-label="What you use" className="flex flex-wrap gap-2 md:gap-3">
        {HAVE.map((x) => { const yes = on.includes(x), Icon = yes ? Check : Plus; return <button key={x} type="button" aria-pressed={yes} onClick={() => setOn((a) => (yes ? a.filter((y) => y !== x) : [...a, x]))} className={cn("flex h-12 items-center gap-2 rounded-full border px-5 text-md transition-colors md:h-14 md:px-7 md:text-lg", yes ? "border-ink bg-ink text-ground" : "border-line bg-panel hover:border-ink")}><Icon className="size-4" aria-hidden />{x}</button>; })}
      </div>
      <ul aria-live="polite" className="mt-10 min-h-[300px] md:mt-14">
        {lines.map(([who, what]) => <li key={who.slice(0, 4)} className="unbox max-w-[34ch] py-2 font-head text-[24px] leading-[1.25] md:text-[34px]">{who} <span className="text-muted">{what}</span></li>)}
        {!lines.length && <li className="py-2 font-head text-[24px] text-muted md:text-[34px]">Nothing? Then {NAME} works from your mailbox alone.</li>}
      </ul>
      <p className="mt-6 max-w-[80ch] text-sm text-muted">Gmail, Slack and WhatsApp are in every plan, the rest comes with Autopilot and Fleet. Set up under Settings with your own keys. Other shipping lines work too when they follow the DCSA standard and sign in with one key. Names belong to their owners, who are not partners of ours. CargoWise and SAP are new: try them on your test system first.</p>
    </div>
  );
}
