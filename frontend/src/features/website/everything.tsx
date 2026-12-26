/** The whole list. Each line is a thing the app does today; take it out here when it is taken out there. */
import { Fold } from "@/ui";

const ALL: [string, string[]][] = [
  ["Inbox", ["Mail sorted by what it is about, with a deadline for each reply", "Shipment details read out of emails and attachments", "Warnings for lookalike addresses and changed bank details", "Replies drafted from what is on file", "Snooze, assign, notes and reply templates", "An undo window on every email"]],
  ["Quotes", ["Several vendors asked at once, answers side by side", "Prices from your contracts, with every assumption spelled out", "Vendors suggested by lane, answers and past work", "Your markup added, valid-until and terms included", "Customers accept or decline from a link", "Paste a WhatsApp message and get a quote started"]],
  ["Rates and bills", ["Rate sheets from Excel, CSV, PDF, scans and photos", "Unclear rows wait for you, none is dropped in silence", "Bills checked line by line, down to the cell of the rate sheet", "Duplicate bills caught", "Queries to the carrier written, with both papers attached", "Offers in different currencies compared"]],
  ["Shipments", ["Steps, dates and a document checklist for each job", "Carrier cut-offs read from booking emails", "Papers compared with the shipment, differences pointed out", "Free time counted, with what each late day costs", "A map, and a tracking page for your customer", "Departure and arrival ticked off by the shipping line"]],
  ["When it goes wrong", ["Breakdowns, closed roads and missed ships noticed in the mail", "Vendors report trouble from their own page, on a phone", "Cargo left behind or held is flagged", "Other vendors asked to take over, without naming your customer", "Cargo added late goes to the vendor with the right question", "Late steps and missing papers chased"]],
  ["Vendors and customers", ["No account needed: private links for both", "Vendors send prices, updates, papers and invoices", "Scorecards: speed, price, on time, billing right", "Licence and insurance dates watched", "Customers never see cost or vendor", "Vendors never see the customer or your price"]],
  ["Your company", ["Seven roles, each with its own work list", "Reports on speed, win rate, margin and lanes", "Ask a question in plain words, get an answer from your records", "A history of who did what, agents included", "Several client companies on one installation, kept apart", "Works on a phone, in light and dark"]],
];

/** On a phone one line per area, opened on demand. Wider screens show it all. */
export const Everything = () => (
  <>
    <div className="border-t border-line md:hidden">{ALL.map(([title, items]) => <Fold key={title} title={title} note={items.length}><ul className="divide-y divide-line">{items.map((x) => <li key={x} className="py-2.5">{x}</li>)}</ul></Fold>)}</div>
    <div className="hidden gap-x-12 md:block md:columns-2 lg:columns-3">
      {ALL.map(([title, items]) => (
        <section key={title} className="mb-12 break-inside-avoid" aria-label={title}>
          <h3 className="border-b border-ink pb-3 text-xl">{title}</h3>
          <ul className="divide-y divide-line">{items.map((x) => <li key={x} className="py-2.5">{x}</li>)}</ul>
        </section>
      ))}
    </div>
    <p className="mt-6 text-muted md:mt-0">Rate sheets, and agents that send by themselves, come with the Team plan. Everything else is in both.</p>
  </>
);
