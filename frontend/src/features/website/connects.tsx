/** The systems it talks to. Only names of what there is a connection for in Settings today. */
import { ArrowDownLeft, ArrowLeftRight, ArrowUpRight, type LucideIcon } from "lucide-react";

const BOTH: [LucideIcon, string] = [ArrowLeftRight, "Both ways"], IN: [LucideIcon, string] = [ArrowDownLeft, "Comes in"], OUT: [LucideIcon, string] = [ArrowUpRight, "Goes out"];
const GROUPS: { title: string; items: { name: string; way: [LucideIcon, string]; text: string }[] }[] = [
  { title: "Shipping lines", items: [
    { name: "Maersk", way: IN, text: "Departures, arrivals and new dates" },
    { name: "Hapag-Lloyd", way: IN, text: "The same, straight from the line" },
    { name: "CMA CGM", way: IN, text: "The same, straight from the line" },
    { name: "Other lines", way: IN, text: "Those on the DCSA tracking standard that sign in with one key" },
  ] },
  { title: "Your TMS and ERP", items: [
    { name: "CargoWise", way: BOTH, text: "Shipments come in, steps and dates go back" },
    { name: "SAP S/4HANA", way: OUT, text: "Bills you approved, parked for posting, each one once" },
    { name: "Anything else", way: BOTH, text: "An API with keys, and signed messages for every change" },
    { name: "EDI invoices", way: IN, text: "X12 210 and 310, EDIFACT INVOIC" },
  ] },
  { title: "Your people", items: [
    { name: "Slack", way: OUT, text: "Problems, delays, free time, wrong bills. Nothing else" },
    { name: "WhatsApp", way: OUT, text: "The same four, for whoever is on duty" },
    { name: "Your mailbox", way: BOTH, text: "Gmail and others with IMAP and SMTP" },
  ] },
];

export function Connects() {
  return (
    <div className="grid gap-x-10 gap-y-12 md:grid-cols-3">
      {GROUPS.map((g) => (
        <section key={g.title} aria-label={g.title}>
          <h3 className="border-b border-ink pb-3 text-lg">{g.title}</h3>
          <ul className="divide-y divide-line">
            {g.items.map(({ name, way: [Icon, way], text }) => (
              <li key={name} className="py-4">
                <p className="flex items-center justify-between gap-3"><span className="font-head text-xl">{name}</span><span className="flex shrink-0 items-center gap-1.5 text-sm text-muted"><Icon className="size-4" aria-hidden />{way}</span></p>
                <p className="mt-0.5 text-muted">{text}</p>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
