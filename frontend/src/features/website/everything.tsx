/** The whole list. Each line is a thing the app does today; take it out here when it is taken out there. */
import { Fold } from "@/ui";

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
  ["Your company", ["Seven roles, each with its own work list", "Reports on speed, win rate, margin and lanes", "Ask a question in plain words, get an answer from your records", "A history of who did what, agents included", "Several client companies on one installation, kept apart", "Works on a phone, in light and dark"]],
];

export const Everything = () => (
  <>
    <div className="border-t border-line">{ALL.map(([title, items]) => <Fold key={title} title={title} note={items.length}><ul className="divide-y divide-line">{items.map((x) => <li key={x} className="py-2.5">{x}</li>)}</ul></Fold>)}</div>
    <p className="mt-6 text-muted">Rate sheets, and agents that send by themselves, come with the Team plan. Everything else is in both.</p>
  </>
);
