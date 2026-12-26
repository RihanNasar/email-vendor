# Architecture

Purser turns a freight mailbox into a work queue: requests become quotes, vendors are asked for
rates, a won quote becomes a shipment, vendor bills are checked against what was agreed, and the customer is invoiced.

FastAPI serves the API from a few processes. One of them, whoever holds a lease in the database, also runs the background
worker. React talks to it over JSON.
Vendors and customers use signed links under `/p/...` and never need an account.

```
backend/app
  core/        config, database, tenancy, roles, login and signed links, migrations, leases
  domain/      models.py (all tables), schemas.py (the API contract), outbox, events, settings, refs
  services/    business rules for quotes, partners, customers, shipments, invoices, files, insights
  mail/        parser, transport (IMAP/SMTP), microsoft (Graph), sync (inbound), intake (what a mail means), sender (outbound)
  ai/          one client, the prompts, and rule-based fallbacks for when there is no key
  automation/  registry (what each agent may do), config, runner (what they do)
  api/         thin routes: parse, call a service, commit, return a schema
  worker.py    the loop: sync mail, send the outbox, run agents, tell and ask other systems
```

## Many companies, many roles

A client company is a `Workspace`. A `User` is a login, and a `Membership` gives it a role in a workspace, so one person
can work for several companies.

- Tables that belong to a client extend `Owned` and have a `workspace_id`. `core/tenancy.py` adds "only this workspace" to
  every ORM query and stamps every row. A query that does not know its workspace raises `NoWorkspace`; it never
  answers with everyone's data. Raw SQL skips this, so do not use it on client data.
- A request gets its workspace from the login token, a public link from its token, the worker from `tenancy.scope(id)`.
  `tenancy.everywhere(db)` is the exception, for finding whose link was opened and for counting on the Clients page.
- `core/roles.py` says what each role may change. Everyone in a company can read everything in it, margins included.
- `api/platform.py` is for whoever runs the installation (`User.platform_admin`). A visit to a client uses a token with
  the `support` claim: two hours, view only even for someone who has a role there, and written in the client's history.
- The worker gives each company its own turn, so a mailbox that hangs or fails holds nobody else up. When a company's
  AI budget is used up, rules take over until the next month.

`tests/test_journey.py` runs one job from the first email to a disputed invoice, for two companies at once.

## Rules that keep it safe

1. **Every email and WhatsApp message goes through `domain/outbox.queue()`.** Nothing else touches SMTP or sends to Meta. It decides whether a
   message waits for a person or gets an undo window.
2. **Agents have a ceiling.** `automation/registry.py` lists the modes each may be given. Prices, rate
   requests and money disputes always wait for a person. The assistant has no way to act: it can suggest one of the
   actions in `services/actions.py`, which runs when a person presses the button, with that person's rights.
3. **AI output is a claim, not a fact.** Values read by AI carry `field_meta` (source, evidence, confidence,
   `verified=False`) until a person confirms them. An offer read from email has `needs_review=True`, and a
   quote built on it cannot be sent.
4. **Mail content is untrusted.** It is data for the model, never instructions, and HTML is shown in a
   sandboxed frame.
5. **Every route needs a login** except login, setup, health, signed file links and `/public/*`.
6. **Vendors never see** the customer, other vendors or our prices. **Customers never see** cost, margin or vendors.

7. **Every call to an address a client typed goes through `core/outbound.request()`.** It allows public https addresses
   only, connects to the very address it checked, and follows no redirects.
8. **A system's key is not a login.** It opens `/system/*` (`api/system.py`) and nothing else. It cannot send mail, set a
   price or approve a bill.

## Other systems

`events.record()` calls `domain/topics.announce()`, which writes a `Delivery` for every connection that asked for this kind of
event, in the same transaction. The worker sends them (`services/connections.py`): in order for each connection, at least
once. So a new kind of notice needs a topic, and nothing at the place where the thing happens.

`services/carriers.py` asks shipping lines and keeps the answer in `Tracking`, apart from the shipment. It takes over only
what the line changed since last time, only at the shipment's own origin and destination, and takes back only a problem it
raised itself.

`services/whatsapp.py` is a second inbox. Someone on WhatsApp has an address like `971501234567@whatsapp.invalid`
(`domain/channels.py`), so finding people, approving, undoing and the agents work as they do for mail. Only `mail/sender.py`
knows the difference. What Meta tells us is kept in `Incoming` first and handled by the worker.

`services/job_sheets.py` reads the Excel sheet a team keeps its jobs in, and makes one that can be read back. A cell counts only
when a person changed it since last time (`Shipment.sheet_said`, or the hidden tab in our own download), so an old file never
undoes what a shipping line said since. A job that is not certain is left out and named.

`services/receivables.py` makes our invoices to customers (`CustomerInvoice`; bills from vendors are `Invoice`). A number is given
only when one goes out, and from then on it is not changed, only cancelled. Who we are and where to pay is copied into it that day.
Nothing an agent does here leaves without a person.

`services/disruptions.py` finds trouble in mail with fixed rules. It marks the shipment and quotes the sentence; writing to
anybody is a draft for a person. `services/pdf_tables.py` rebuilds tables by position. When two figures could belong to one
cell they are kept apart, so the reader reports them and never joins them.

Scanned sheets are read by Tesseract on this server (`services/scans.py`), three times, and a figure is sure only when two
readings agree. A row that is not certain has `check` set, and `rates.usable()` keeps it out of every price until a person confirms it.

## Conventions

- Datetimes in the database are naive UTC (`core.db.utcnow()`). Incoming aware datetimes are converted with
  `core.db.to_naive_utc`. The API always answers with a `Z`.
- Services take a `Session`, flush, and never commit. Routes and worker steps commit. Expected problems are raised
  as `HTTPException` with a message written for the person reading it.
- A PATCH only changes fields that were sent: `body.model_dump(exclude_unset=True)`.
- Money is a float with 2 decimals plus a currency. Convert with `settings_store.convert`, which returns None when
  there is no rate: never add amounts across currencies or treat unknown as 0.
- History goes through `events.record(db, entity_type, entity_id, verb, text, actor)`; `text` is ready to show.
- Lists avoid N+1 queries (`selectinload`, grouped aggregates).
- Logs use `logging`, never `print`, and never contain mail bodies or passwords.
- Everything works on PostgreSQL and SQLite, with and without an AI key.

## Service interfaces

Modules call each other only through these. `actor` is `events.Actor`.

```python
# services/quotes.py
REQUIRED_FIELDS: dict[kind, list[str]]                       # what "missing" means per kind
FIELD_LABELS: dict[str, str]                                 # "weight_kg" -> "weight"
missing_fields(quote) -> list[str]
create_quote(db, *, fields: dict, meta: dict[str, dict], kind="freight", items=(), contact_name, contact_email,
             customer=None, thread=None, actor, owner=None) -> Quote
merge_fields(db, quote, fields, meta, actor) -> list[str]    # fills gaps; never overwrites a verified value
request_info_email(db, quote) -> tuple[str, str]             # subject, body asking for the missing fields
record_offer(db, quote, partner, *, currency, lines, source, message=None, needs_review=False, evidence=None,
             transit_days=None, free_days=None, valid_until=None, carrier=None, routing=None, notes=None,
             actor) -> Offer                                  # answers the rate request, withdraws reminders
record_decline(db, rate_request, reason, actor)
decide(db, quote, outcome, reason, actor, notify_partners=True)   # won -> shipments.create_from_quote
reminder_email(db, rate_request) -> tuple[str, str]
followup_email(db, quote) -> tuple[str, str]
mark_sent(db, item: OutboxItem)                               # called by the sender for rate_request/quote kinds
to_brief(quote), to_row(...), to_out(db, quote)

# services/partners.py
find_by_email(db, address) -> Partner | None                  # exact, else unique company-domain match
scorecards(db, partner_ids) -> dict[int, schemas.Scorecard]
compliance(partner) -> "ok|expiring|expired|unknown"

# services/customers.py
resolve(db, *, email, name=None) -> Customer                  # find or create; free-mail domains match on address only

# services/shipments.py
create_from_quote(db, quote, actor) -> Shipment
create(db, *, fields, ..., actor) -> Shipment                 # default milestones and document checklist
find_by_reference(db, text) -> Shipment | None                # S-ref, container, B/L, booking, customer ref; None if ambiguous
attach_file(db, shipment, file, *, doc_type=None, actor) -> DocumentSlot | None
complete_milestone(db, shipment, code, *, done_at=None, note=None, actor)
free_time(shipment, today=None) -> schemas.FreeTime | None
missing_documents(shipment) -> list[str]
document_request_email(db, shipment) -> tuple[str, str]
status_email(db, shipment) -> tuple[str, str]
to_brief, to_row, to_out

# services/invoices.py
create(db, *, partner, number, currency, lines, shipment=None, file=None, issued_on=None, due_on=None, source, actor) -> Invoice
audit(db, invoice) -> list[dict]
dispute_email(db, invoice) -> tuple[str, str]

# services/files.py   store, store_upload, to_out, load
# services/threads.py (owned by mail) to_row, to_out, outbox_out(db, item)

# ai/client.py
enabled() -> bool
complete_json(db, *, operation, system, user, schema: type[BaseModel], thread_id=None, images=()) -> BaseModel | None
complete_text(db, *, operation, system, user, thread_id=None) -> str | None
                                                              # None on no key or any failure: callers fall back to rules
# ai/extract.py
read_request(db, text, *, thread_id=None) -> Extraction       # .kind .fields .meta .items ; AI, else rules
read_offer(db, text, *, thread_id=None) -> OfferReading | None
read_invoice(db, text, *, thread_id=None) -> InvoiceReading | None
# ai/documents.py
analyse(db, file, *, thread_id=None) -> None                  # fills file.text, doc_type, doc_confidence, extracted
```

## Upgrading from v1

New tables sit beside the old ones. On first start `core/legacy_import.py` copies vendors, mail, replies, jobs,
categories, mailbox settings and the admin login across. The old tables are read, never changed, so rolling back
means running the old version again.
