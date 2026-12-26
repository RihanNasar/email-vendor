/** The whole list. Each line is a thing the app does today; take it out here when it is taken out there. */
import { useState } from "react";
import { Check } from "lucide-react";
import { cn } from "@/lib/cn";

const ALL: [string, string[]][] = [
  ["Inbox", ["Mail sorted by what it is about, with a deadline for each reply", "Shipment details read out of emails and attachments", "Warnings for lookalike addresses and changed bank details", "Replies drafted from what is on file", "Snooze, assign, notes and reply templates", "An undo window on every message"]],
  ["WhatsApp", ["Messages to your business number, next to your email", "Voice messages written out, photos and files kept", "Several short messages read as one request", "Vendors asked for rates there, and their prices read", "Customers and vendors recognised by their number", "The same approvals and undo as for email"]],
  ["Excel", ["Your own job sheet read as it is, in any layout", "What would change is shown before anything is saved", "Only cells somebody changed count, so an old file undoes nothing", "One row for each container is understood", "Any list of shipments back as an Excel file you can change and return"]],
  ["Quotes", ["Several vendors asked at once, answers side by side", "Prices from your contracts, with every assumption spelled out", "Vendors suggested by lane, answers and past work", "Your markup added, valid-until and terms included", "Customers accept or decline from a link", "Paste any message and get a quote started"]],
  ["Rates and bills", ["Rate sheets from Excel, CSV, PDF, scans and photos", "Unclear rows wait for you, none is dropped in silence", "Bills checked line by line, down to the cell of the rate sheet", "Duplicate bills caught", "Queries to the carrier written, with both papers attached", "Offers in different currencies compared"]],
  ["Getting paid", ["The customer's invoice prepared on delivery, from the price they accepted", "Costs vendors charged on top pointed out before it goes", "A PDF and a page with your bank details, and when they opened it", "Reminders written when it is late", "What customers owe you, and how late it is", "What each job really made"]],
  ["Shipments", ["Steps, dates and a document checklist for each job", "Carrier cut-offs read from booking emails", "Papers compared with the shipment, differences pointed out", "Free time counted, with what each late day costs", "A map, and a tracking page for your customer", "Departure and arrival ticked off by the shipping line"]],
  ["When it goes wrong", ["Breakdowns, closed roads and missed ships noticed in the mail", "Vendors report trouble from their own page, on a phone", "Cargo left behind or held is flagged", "Other vendors asked to take over, without naming your customer", "Cargo added late goes to the vendor with the right question", "Late steps and missing papers chased"]],
  ["Vendors and customers", ["No account needed: private links for both", "Vendors send prices, updates, papers and invoices", "Scorecards: speed, price, on time, billing right", "Licence and insurance dates watched", "Customers never see cost or vendor", "Vendors never see the customer or your price"]],
  ["Your company", ["Seven roles, each with its own work list", "Reports on speed, win rate, margin and lanes", "Ask a question in plain words, get an answer from your records", "A history of who did what, agents included", "Several client companies on one installation, kept apart", "Works on a phone, in the browser"]],
];

const ABOUT: Record<string, string> = {
  "Inbox": "Your mail, sorted and half answered", "WhatsApp": "Next to your mail, read the same way", "Excel": "Your own sheet, in and out", "Quotes": "From request to price, without retyping",
  "Rates and bills": "Any rate sheet in, no wrong bill out", "Getting paid": "From delivery to money in the bank", "Shipments": "Every step, paper and deadline", "When it goes wrong": "Trouble noticed early, plan B ready",
  "Vendors and customers": "Pages for both, no login needed", "Your company": "Who does what, and how it goes",
};

/** Ten doors. Each opens on what is behind it, one at a time. */
export function Everything() {
  const [at, setAt] = useState(0), [title, items] = ALL[at];
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] lg:gap-6">
      <div role="group" aria-label="Areas" className="grid gap-2 sm:grid-cols-2 lg:grid-cols-1">
        {ALL.map(([name], i) => (
          <button key={name} type="button" aria-pressed={i === at} onClick={() => setAt(i)} className={cn("flex items-baseline justify-between gap-4 rounded-md px-5 py-3.5 text-left transition-colors", i === at ? "bg-ink text-ground" : "bg-panel shadow-relief hover:bg-sunken")}>
            <span className="font-head text-lg">{name}</span><span className={cn("text-right text-sm max-sm:hidden sm:max-lg:hidden", i === at ? "text-ground/70" : "text-muted")}>{ABOUT[name]}</span>
          </button>
        ))}
      </div>
      <div key={title} aria-live="polite" className="unbox rounded-lg bg-panel p-6 shadow-relief md:p-9">
        <h3 className="text-2xl">{title}</h3><p className="mt-1 text-muted lg:hidden">{ABOUT[title]}</p>
        <ul className="mt-5 divide-y divide-line">{items.map((x) => <li key={x} className="flex gap-3 py-3 text-md"><Check className="mt-1 size-4 shrink-0" aria-hidden />{x}</li>)}</ul>
        {title === "Rates and bills" && <p className="mt-4 text-sm text-muted">Rate sheets come with Autopilot and Fleet.</p>}
      </div>
    </div>
  );
}
