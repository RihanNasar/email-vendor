# Purser

A work desk for freight forwarders, and for the vendors and dealers they buy from. One installation serves many client
companies, each with its own data, team, mailbox and agents. It reads the shared mailbox, the
WhatsApp number and the Excel sheet jobs are kept in, and turns them into work that moves: requests become quotes, vendors get asked
for rates, a won quote becomes a shipment, vendor bills are checked against the price that was agreed, and the customer gets an
invoice and a reminder.

**What it does**

- **Desk**: one list of what needs a person now, most urgent first.
- **Inbox**: conversations sorted by what they are about, with the shipment details already read out of them, and
  warnings when a mail looks like payment fraud.
- **Mailboxes**: Gmail and any IMAP mailbox with a password, Microsoft 365 and Outlook.com by signing in, shared addresses too.
- **WhatsApp**: messages to a WhatsApp Business number are conversations next to the email. Voice messages are written out, and
  vendors can be asked for rates there.
- **Excel**: the team's own job sheet is read as it is, and handed back up to date. Only cells somebody changed count.
- **Quotes**: ask several vendors at once, compare their offers side by side, add margin, send the customer a link.
- **Vendor links**: vendors answer rate requests, update shipments and send documents and invoices from a link. No account.
- **Customer links**: customers accept or decline a quote and follow their shipment from a link.
- **Shipments**: milestones, carrier cut-offs, document checklist, and a free-time clock that warns before demurrage starts.
- **Rate sheets**: import a carrier's Excel, CSV, PDF, scan or photo as it is. Rows that are not clear wait for a person. Once a person approves it, new requests are priced from it,
  with every assumption spelled out. Read by rules, never by AI.
- **Invoices**: every vendor bill is compared line by line with the agreed rate, or with the contract that held on the day
  the cargo left. Each difference points at the line on the bill and the cell in the rate sheet. EDI invoices (X12 210 and
  310, EDIFACT INVOIC) are read too.
- **Getting paid**: the customer's invoice is prepared when a job is delivered, from the price they accepted, with what vendors charged
  on top pointed out. It goes out as a PDF and a page, and a reminder is written when it is late. Each job shows what it really made.
- **Carrier tracking**: Maersk, Hapag-Lloyd, CMA CGM and other lines on the DCSA standard are asked where cargo is. Departures,
  arrivals and dates follow by themselves, and cargo that stays behind is flagged.
- **Problems on the way**: a sick driver, a closed road or cargo added late is noticed in the mail, or reported by the vendor on
  their page, and other vendors can be asked to take over.
- **Connections**: CargoWise and SAP S/4HANA are connected directly, and any other TMS or ERP hears about every change and can update shipments with a key. Slack and WhatsApp get only what
  needs a person. See [docs/CONNECTING.md](docs/CONNECTING.md).
- **Scorecards and reports**: response time, price against the market, on-time record, win rate and margin by lane.
- **Agents**: eighteen of them, each set to off, ask me first, or automatic. One picks vendors for a request and writes to
  them, one compares the offers and prices the quote, others chase rates, documents, answers and payments, read cut-offs from booking emails and tell customers when cargo moves. Prices, rate requests,
  invoices and money disputes always wait for a person. Every mail has an undo window.
- **Ask**: questions about quotes, vendors and shipments, answered from your own records, with a button for the next step.
- **Clients**: whoever runs the installation adds companies, sets an AI budget for each, sees how much they use it, and
  can pause them. Looking into a client is view only and is written in the client's history.
- **Roles**: owner, admin, all-rounder, sales, operations, accounts and view only. The desk shows each what is theirs to do.

Values read by AI show a dashed box until a person confirms them. Without an AI key everything still works; rules take
over the sorting and reading.

## Try it

You need Python 3.11+, Node 22 and pnpm, and `tesseract-ocr` to read scanned rate sheets.

```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # MAIL_TRANSPORT=console: nothing is really sent
python -m app.cli seed          # optional demo data
uvicorn app.main:app --reload

cd frontend                     # in a second terminal
pnpm install
pnpm dev                        # http://localhost:5173
```

The demo login is `demo@purser.example` / `demo-password`. `sales@`, `ops@`, `accounts@` and `viewer@` at the same
address show the other roles, and `owner@harbourline.example` is a second client. All have the same password. Without the seed, the app asks you to create the first
account.

## Put it online

The backend is one container (`backend/Dockerfile`), the frontend is static files (`pnpm build`, then `dist/`).

| Setting | Why |
|---|---|
| `DATABASE_URL` | PostgreSQL. Without it data goes into a file inside the container and is lost on redeploy. |
| `PUBLIC_APP_URL` | The frontend's address. Used in links to vendors and customers, and it is the origin browsers may call from. |
| `CORS_ORIGINS` | Only if people open the app from other addresses too. Comma separated. |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Creates the first owner. Without them, whoever opens a new install first can claim it. |
| `OPENAI_API_KEY` | Turns AI on. `AI_MODEL` picks the model. |
| `WEB_CONCURRENCY` | Processes that answer requests, 2 by default. About one per CPU core. |
| `MAIL_TRANSPORT` | `smtp` sends for real (the default). `console` only pretends. |
| `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET` | Lets people connect a Microsoft 365 or Outlook.com mailbox. See [docs/CONNECTING.md](docs/CONNECTING.md). |
| `VITE_API_BASE_URL` | When building the frontend: the backend's address. Defaults to `frontend/.env.production`. |

### The website, sign-up and plans

Off until you switch it on, because it lets anyone start a trial on your server. Prices, limits and the length of the
trial are in one file, `backend/app/domain/plans.py`; the website, the app and Stripe follow it.

| Setting | Why |
|---|---|
| `SIGNUP_ENABLED=true` | Shows the website at `/` and opens sign-up. |
| `SYSTEM_EMAIL_FROM`, `SYSTEM_SMTP_*` | Sends "confirm your email" and "choose a new password". Sign-up stays closed without it. |
| `SALES_EMAIL` | "Write to us" on the website and under Settings, Plan. |
| `SALES_PHONE` | "Talk to us" on the website. Shows the page with prices, also while sign-up is closed. |
| `STRIPE_SECRET_KEY` | Card payment. Products and prices are made in Stripe by themselves on first use. Try a test key first. |
| `STRIPE_WEBHOOK_SECRET` | From the webhook you add in Stripe for `<backend>/api/v1/billing/webhook`, with the events `checkout.session.completed` and `customer.subscription.created`, `.updated` and `.deleted`. |

Also save the customer portal settings once in Stripe, so "Card and invoices" opens. When a trial or subscription ends,
that company can still look at everything, but nothing changes and no mail moves. Clients you add yourself are "Managed":
no limits, and you charge them your own way.

The first owner also runs the platform, and finds **Clients** in the menu. Every setting is listed in `backend/.env.example`. The mailbox is connected in the app under Settings.

### Coming from version 1

1. Back up the database.
2. Set `PUBLIC_APP_URL` on the backend. Version 1 let any website call the API; this one does not.
3. Deploy backend and frontend together. The API changed, so an old one does not work with a new one.
4. On first start the backend copies vendors, mail, replies, jobs, categories, the mailbox and the admin login into new
   tables. The old tables are read, never changed, so going back means running the old version again.
5. Sign in with the old login. If it still has the password version 1 shipped with, you have to choose a new one.
6. Check **Settings → Mailbox** and change the mailbox password: version 1 showed it to anyone who knew the address.
7. Agents start on "ask me first". Version 1 answered customers by itself; turn that on per agent when you trust it.

## Work on it

```bash
cd backend && ruff check app tests && pytest -q     # TEST_POSTGRES_URL=postgresql://... also tests upgrades there
cd frontend && pnpm lint && pnpm test && pnpm build
```

After changing `backend/app/domain/schemas.py`, regenerate the frontend's types:

```bash
cd backend && python -m app.cli openapi > ../docs/openapi.json && cd ../frontend && pnpm types
```

After changing `models.py`: `alembic revision --autogenerate -m "what changed"`, then read what it wrote.

Locked out? `python -m app.cli reset-password you@example.com`.

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): how the parts fit and the rules that keep it safe
- [docs/CONNECTING.md](docs/CONNECTING.md): Microsoft mailboxes, WhatsApp, shipping lines, TMS and ERP, EDI, Slack
- [docs/DESIGN.md](docs/DESIGN.md): the look, and how screens are built
