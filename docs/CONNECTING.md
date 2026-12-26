# Connecting other systems

Everything here is set up by an owner or admin under **Settings, Connections**. Keys are stored encrypted and never
shown again.

## A mailbox at Microsoft 365 or Outlook.com

People sign in at Microsoft, under **Settings, Mailbox**. No password is typed or kept here, and it works where a company
has switched IMAP and SMTP off, because mail is read and sent through Microsoft Graph (`mail/microsoft.py`).

Whoever runs the server does this once, for all clients:

1. At [entra.microsoft.com](https://entra.microsoft.com), *App registrations, New registration*. Accounts: *any organizational
   directory and personal Microsoft accounts*.
2. Redirect URI, type **Web**: `<PUBLIC_APP_URL>/connect/microsoft`.
3. *API permissions*, Microsoft Graph, **delegated**: `User.Read`, `Mail.ReadWrite`, `Mail.Send`, `Mail.ReadWrite.Shared`,
   `Mail.Send.Shared`, `offline_access`.
4. *Certificates & secrets, New client secret*. Set `MICROSOFT_CLIENT_ID` and `MICROSOFT_CLIENT_SECRET`. Note when the secret
   runs out: from that day no Microsoft mailbox works until there is a new one.
5. Get the app *publisher verified*. Without it most companies only let their IT team approve it. The screen makes a link for them.

For an address several people share, sign in as someone with *Full Access* and *Send As* for it, and fill in the shared address.
The sign-in lasts as long as it is used. A changed password or a removed account ends it, and the screen then says so.

## Shipping lines

Purser asks the line about each open sea shipment every four hours (change it under Agents, *Carrier tracking*). It looks
up the B/L first, then the booking, then the container. A shipment belongs to a line when its carrier name or the first
letters of its B/L say so, or when the line's vendor has the job.

| Line | What you need |
|---|---|
| Maersk | Consumer key and secret, with access to Track & Trace |
| Hapag-Lloyd | Client ID and secret |
| CMA CGM | API key |
| Another line | Their `/events` address and one key in a header. It has to follow DCSA Track & Trace 2.x |

MSC signs in with a certificate, which is not supported.

What it does with the answer: ticks off *departed*, *arrived* and *out for delivery* (once every full box has left the port),
moves departure and arrival dates, and fills in the ship and an empty container number. It only acts on events at the
shipment's own origin and destination. A date somebody corrected by hand stays until the line changes theirs. Cargo that
has not left a day after its planned departure, or that is on hold, is marked as a problem, and unmarked when it moves.

## Your TMS or ERP: being told

Add an https address. Purser posts JSON to it for each change you choose:

```json
{
  "id": "evt_1841",
  "topic": "shipment.dates",
  "at": "2027-01-04T09:12:44Z",
  "text": "ETA moved from 12 Jan to 15 Jan",
  "by": {"type": "agent", "name": "Carrier tracking"},
  "data": {"from": "2027-01-12", "to": "2027-01-15"},
  "shipment": {"ref": "S-1027", "external_ref": "CW-77001", "status": "in_transit", "eta": "2027-01-15", "...": "..."}
}
```

`shipment`, `invoice` or `quote` is how it stands now, which may be newer than the event. Answer with any 2xx.

- **In order.** One message at a time per connection. While your system is down the rest waits, and is tried for about two
  days. A 400 or 422 means "this one is no good": it is given up, and the next one follows.
- **At least once.** The same message can come twice. Use `id` (also in the header `Purser-Event`) to notice.
- **Your own changes come back.** What you change with a key is reported too, with the name of the key in `by`. Skip those.
- **Check the sender.** `Purser-Signature: t=1767517964,v1=<hex>` holds HMAC-SHA256 over `<t>.<raw body>` with the signing
  secret. Refuse a `t` that is more than a few minutes old.

```python
expected = hmac.new(secret.encode(), f"{t}.".encode() + raw_body, hashlib.sha256).hexdigest()
ok = hmac.compare_digest(expected, v1)
```

CargoWise and SAP do not take this. They have connectors of their own, below, built into the backend. Nothing else has to
run in between.

## Your TMS or ERP: asking and changing

Make a key and send it as `Authorization: Bearer pur_...`. The full description is at `<backend>/docs`, under *system*.
`{ref}` is our number (`S-1027`) or yours (`external_ref`).

| | |
|---|---|
| `GET /api/v1/system/shipments?updated_since=` | Oldest change first. Pass `next` back as `after` |
| `GET /api/v1/system/shipments/{ref}` | One shipment |
| `POST /api/v1/system/shipments` | Create. The same `external_ref` again changes it instead |
| `PATCH /api/v1/system/shipments/{ref}` | Only what you send changes |
| `POST /api/v1/system/shipments/{ref}/milestones` | `{"code": "departed", "done_at": "..."}` |
| `GET /api/v1/system/invoices?status=approved` | Bills that may be paid |
| `POST /api/v1/system/invoices/{id}/paid` | Only for a bill a person approved |
| `GET /api/v1/system/customer-invoices?updated_since=` | Your own invoices to customers, for the books. Drafts are left out |
| `POST /api/v1/system/customer-invoices/{number}/paid` | `{"paid_on": "2027-02-03"}`. Ends the reminders |
| `POST /api/v1/system/invoices/edi` | A file, and `vendor_email`. For what you receive over AS2 or a network |

A key cannot send mail, set a price or approve a bill.

Invoices to customers are a normal PDF. They are not reported to a tax authority: where e-invoicing is the law (Saudi Arabia's
ZATCA, India's IRN, Italy's SdI and others), issue the legal invoice from your accounting system and mark it as paid here.

## CargoWise

`services/cargowise.py`, in Universal XML over the HTTP eAdaptor.

- **To CargoWise**: a `UniversalEvent` for each step that is done and each new departure or arrival date, on the shipment whose
  CargoWise number is in *In your TMS* here. `DEP` and `ARV` are set. Other steps need the code your company uses.
- **From CargoWise**: point its outbound eAdaptor to `<backend>/api/v1/system/cargowise`, with any user name and a key from
  Settings as the password. `UniversalShipment` adds or updates a shipment (also inside a consol), `UniversalEvent` moves it.
  Nothing we have is ever emptied, and what CargoWise told us is not told back.
- CargoWise answers 200 even when it refuses. We read the answer, show the reason under Connections, and *Send again* repeats it.

Vendor bills are not sent to CargoWise.

## SAP S/4HANA

`services/sap.py`, through SAP's own supplier invoice service, `API_SUPPLIERINVOICE_PROCESS_SRV`.

- When a person approves a bill here it goes to SAP, **parked** unless you choose to post at once.
- Each vendor needs its SAP number (*Number in your ERP*). Without it the bill waits under Connections and says so.
- Before sending we ask SAP whether it has the bill already, so none is booked twice.
- Every line goes to one G/L account and cost centre. With a tax code SAP works out the tax, and the vendor's own tax line is
  left out.
- That a bill is paid does not come back by itself: SAP can call `/system/invoices/{id}/paid`, or somebody marks it.

The user needs the communication scenario or role for that service. An SAP inside your own network has to be reachable from
this server: run Purser there with `ALLOW_PRIVATE_CONNECTIONS=true`, or let your SAP Cloud Connector or gateway publish it.

Both were built without access to a live system. Try them against a test system first.

## EDI invoices

X12 210 and 310, and EDIFACT INVOIC. They are read from email attachments, from Invoices, *EDI file*, and from the API above.
Each bill in a file finds its own shipment by B/L, booking or container. Credit notes are pointed out and left to a person.
Purser does not speak AS2 or SFTP itself.

## WhatsApp as an inbox

`services/whatsapp.py`, through WhatsApp Business (Cloud API). Under **Settings, Connections, Connect a number**.

1. Make an app at [developers.facebook.com](https://developers.facebook.com/apps) with the product WhatsApp and add your number.
2. Fill in here: the phone number ID, a permanent access token of a system user (`whatsapp_business_messaging`,
   `whatsapp_business_management`) and the app secret.
3. You get an address and a verify token. Fill them in at Meta under *WhatsApp, Configuration*, and subscribe to `messages`. The
   system user's app also has to be subscribed to the WhatsApp Business account, which Meta's own setup does.
4. Send the number a message, then press *Test*.

What it does: each message becomes part of a conversation in the inbox. Files come along. Voice messages are written out when AI
is on (`AI_TRANSCRIBE_MODEL`, empty switches it off). People send one thought in several messages, so it is read once they have been
quiet for twelve seconds. A customer or vendor is recognised by their phone number, which has to be on file **with** its country code.

- **24 hours.** WhatsApp takes free text only within a day of the other side's last message. After that a template is used, when you
  have filled one in: approved by Meta, with exactly one gap, `{{1}}`. Without it the message fails and says why.
- **Vendors who prefer it.** Set *Write to them by* on the vendor. Rate requests, reminders and questions then go to their phone.
- **A price is never guessed onto a request.** With several open, the vendor has to answer the right message or name the Q- number.
- **The same rules as mail.** Drafts wait for a person, there is an undo window, and prices never leave by themselves.
- If the number is also used in the WhatsApp Business app, subscribe to `smb_message_echoes` to see here what was written there.

## Slack and WhatsApp alerts

Both start with the four things that need a person: a problem, a delay of two days or more, free time running out, and a
bill that does not match. Alerts more than a day old are dropped.

- **Slack**: an incoming webhook for the channel.
- **WhatsApp**: a WhatsApp Business account (Cloud API), its phone number ID, a permanent access token, and an approved
  template whose body has exactly one gap, `{{1}}`. Meta charges per message.
