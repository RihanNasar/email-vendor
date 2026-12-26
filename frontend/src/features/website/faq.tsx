/** Ask the purser: pull a luggage tag, and the answer is printed on a slip. */
import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/cn";
import { NAME } from "@/lib/brand";

const ASK: { q: string; short: string; long: string }[] = [
  { q: "Do we have to change how we work?", short: "No.", long: "You connect the mailbox you use now, your WhatsApp Business number if you have one, and bring in the Excel sheet you keep your jobs in. Customers and vendors keep writing to the same address and number, and never need an account." },
  { q: "Which mailboxes work?", short: "Most of them.", long: "Gmail, and any other mailbox that allows IMAP and SMTP. Not sure about yours? Try it during the trial. Nothing in your mailbox is moved or deleted." },
  { q: "Does it replace our system?", short: "It sits beside it.", long: "CargoWise can send shipments here and gets steps and dates back. SAP S/4HANA gets the vendor bills you approved. Any other system can use the API." },
  { q: "Does it do our accounting?", short: "No, only the invoices.", long: "It makes the invoices to your customers, reminds them, and checks what vendors bill you. Your books stay where they are. It does not file e-invoices with a tax authority." },
  { q: "What do we need for WhatsApp?", short: "A business number.", long: "On WhatsApp Business, set up at Meta, who charge for some messages. You can write freely for 24 hours after somebody wrote to you, and with an approved template after that." },
  { q: "How sure is it about a scan?", short: "As sure as it says.", long: "A clean office scan usually reads in full. On a bad one, more rows wait for you to check, and until you do they are not used for a quote or a bill." },
  { q: "Is the tracking live?", short: "Every few hours.", long: "The shipping lines you connect are asked, and report departures, arrivals and new dates. The position on a map is worked out from those dates. It is not a satellite signal." },
  { q: "Can an agent spend our money?", short: "Never.", long: "No agent can send a price, a rate request, an invoice or a dispute without a person. None can book or pay. In SAP a bill arrives parked unless you choose otherwise." },
  { q: "What happens to our data?", short: "It stays apart.", long: "Every company's data is kept separate, and your mailbox password is stored encrypted. Text from your mail is sent to an AI service to be read when AI is switched on. Card details never reach us." },
  { q: "How do we stop?", short: "One button.", long: "Under Settings, Plan. It runs until the end of what you paid for, and after that you can still look things up." },
];
const TILT = [-1.6, 1.1, -0.7, 1.8, -1.2, 0.8, -1.9, 1.3, -0.9, 1.5];

export function Ask() {
  const [slips, setSlips] = useState<{ i: number; n: number }[]>([{ i: 0, n: 1 }]), top = slips[0], count = useRef(1), printer = useRef<HTMLDivElement>(null), asked = useRef(false);
  const ask = (i: number) => { if (i === top.i) return; asked.current = true; count.current++; setSlips([{ i, n: count.current }, ...slips].slice(0, 3)); };
  // On a phone the printer stands below the tags.
  useEffect(() => { const box = printer.current?.getBoundingClientRect(); if (asked.current && box && box.top > window.innerHeight * 0.55) printer.current!.scrollIntoView({ block: "start", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); }, [top.n]);
  return (
    <div className="grid gap-x-16 gap-y-12 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)]">
      <div role="group" aria-label="Questions" className="flex flex-wrap content-start gap-x-3 gap-y-4">
        {ASK.map((a, i) => (
          <button key={a.q} type="button" aria-pressed={i === top.i} onClick={() => ask(i)} style={{ "--tilt": `${TILT[i]}deg` } as React.CSSProperties} className={cn("tag-ask", i === top.i && "is-on")}><span aria-hidden className="tag-hole" />{a.q}</button>
        ))}
      </div>
      <div ref={printer} className="mx-auto w-full max-w-[440px] scroll-mt-28">
        <div className="relative z-10 rounded-lg bg-ink px-6 pb-5 pt-4 text-ground shadow-relief">
          <div className="flex items-center justify-between text-sm"><span>Ask the {NAME.toLowerCase()}</span><span key={top.n} aria-hidden className="printer-light" /></div>
          <div aria-hidden className="mt-4 h-2 rounded-full bg-black shadow-[inset_0_1px_2px_rgb(255_255_255/0.25)]" />
        </div>
        <div className="relative -mt-6 min-h-[360px] px-5" aria-live="polite">
          {slips.map(({ i, n }, depth) => (
            <div key={n} aria-hidden={depth > 0} className={cn("slip", depth === 0 ? "slip-new" : "slip-old")} style={{ "--turn": `${(n % 2 ? 1 : -1) * (2 + depth * 1.6)}deg`, zIndex: 5 - depth } as React.CSSProperties}>
              <div className="slip-paper">
                <p className="flex justify-between text-sm text-muted"><span>{ASK[i].q}</span><span className="num shrink-0 pl-4">No. {String(n).padStart(3, "0")}</span></p>
                <p className="mt-4 font-head text-[34px] leading-[1.08]">{ASK[i].short}</p>
                <p className="mt-3 border-t border-dashed border-edge/50 pt-3 text-md">{ASK[i].long}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
