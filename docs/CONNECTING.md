# Connecting other systems

Everything here is set up by an owner or admin under **Settings, Connections**. Keys are stored encrypted and never
shown again.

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

CargoWise, SAP and most TMS products do not take JSON of any shape. Put a small bridge in between, such as n8n, Make or
your integration partner, that turns these messages into what they expect.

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
| `POST /api/v1/system/invoices/edi` | A file, and `vendor_email`. For what you receive over AS2 or a network |

A key cannot send mail, set a price or approve a bill.

## EDI invoices

X12 210 and 310, and EDIFACT INVOIC. They are read from email attachments, from Invoices, *EDI file*, and from the API above.
Each bill in a file finds its own shipment by B/L, booking or container. Credit notes are pointed out and left to a person.
Purser does not speak AS2 or SFTP itself.

## Slack and WhatsApp

Both start with the four things that need a person: a problem, a delay of two days or more, free time running out, and a
bill that does not match. Alerts more than a day old are dropped.

- **Slack**: an incoming webhook for the channel.
- **WhatsApp**: a WhatsApp Business account (Cloud API), its phone number ID, a permanent access token, and an approved
  template whose body has exactly one gap, `{{1}}`. Meta charges per message.
