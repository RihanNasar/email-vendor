"""A made-up forwarder's workspace, for trying the app and for screenshots.

Every address ends in .example, which can never receive mail. Dates are relative to today.
"""

import io
import random
from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.db import utcnow
from app.domain import channels, outbox, settings_store
from app.domain.events import SYSTEM, Actor, record
from app.domain.models import (
    Connection,
    Customer,
    Label,
    Message,
    Offer,
    Partner,
    Quote,
    RateRequest,
    RateSheet,
    Shipment,
    Template,
    Thread,
    Tracking,
    User,
)
from app.domain.refs import next_ref
from app.services import carriers, disruptions, files, invoices, rates, receivables, shipments, workspaces

LOGIN = "demo@purser.example"
PASSWORD = "demo-password"
US = "desk@purser.example"

PARTNERS: list[dict[str, Any]] = [
    dict(company="Gulf Line Shipping", contact_name="Farah Siddiqui", email="rates@gulfline.example", kind="carrier",
         modes=["sea"], lanes=[("Shanghai", "Jeddah"), ("Ningbo", "Jebel Ali"), ("Shanghai", "Dammam")], preferred=True, rating=5,
         phone="+971 4 555 0110", payment_terms_days=30, insurance=200, license="GL-22019", license_days=300),
    dict(company="Eastwind Consolidators", contact_name="Chen Wei", email="pricing@eastwind.example", kind="forwarder",
         modes=["sea", "air"], lanes=[("Shanghai", "Jeddah"), ("Shenzhen", "Riyadh")], rating=4, phone="+86 21 5550 0142",
         payment_terms_days=15, insurance=18, license="EW-8841", license_days=120),
    dict(company="Red Sea Clearance", contact_name="Omar Bakhash", email="ops@redseaclearance.example", kind="customs_broker",
         modes=["sea", "air", "road"], lanes=[("", "Jeddah")], currency="SAR", rating=4, preferred=True, phone="+966 12 555 0177",
         payment_terms_days=14, insurance=140, license="ZATCA-40127", license_days=9),
    dict(company="Desert Haul Transport", contact_name="Khalid Otaibi", email="dispatch@deserthaul.example", kind="trucker",
         modes=["road"], lanes=[("Jebel Ali", "Riyadh"), ("Jeddah", "Riyadh"), ("Dammam", "Riyadh")], currency="SAR", rating=3,
         phone="+966 11 555 0129", payment_terms_days=30, insurance=-6, license="TGA-5519", license_days=220),
    dict(company="Skybridge Cargo", contact_name="Anita Rao", email="quotes@skybridge.example", kind="carrier", modes=["air"],
         lanes=[("Mumbai", "Dubai"), ("Frankfurt", "Dubai"), ("Shenzhen", "Riyadh")], rating=4, phone="+971 4 555 0191",
         payment_terms_days=7, insurance=260, license="IATA-91-4", license_days=400),
    dict(company="Harbour Gate Logistics", contact_name="Tom Becker", email="desk@harbourgate.example", kind="forwarder",
         modes=["sea", "road"], lanes=[("Hamburg", "Jeddah"), ("Shanghai", "Jeddah")], currency="EUR", phone="+49 40 5550 118",
         payment_terms_days=30, insurance=90, license="HG-1127", license_days=80),
    dict(company="Al Noor Building Supplies", contact_name="Yusuf Karim", email="sales@alnoorsupplies.example", kind="supplier",
         modes=[], lanes=[], currency="AED", rating=4, phone="+971 6 555 0163", payment_terms_days=30),
    dict(company="Pacific Tile Dealers", contact_name="Mei Lin", email="trade@pacifictile.example", kind="dealer", modes=[], lanes=[],
         phone="+86 757 5550 171", payment_terms_days=0),
    dict(company="Creek Side Warehousing", contact_name="Priya Nair", email="bookings@creekside.example", kind="warehouse", modes=[],
         lanes=[("Jebel Ali", "")], currency="AED", rating=3, phone="+971 4 555 0135", payment_terms_days=30, insurance=45),
]  # fmt: skip

CUSTOMERS = [
    dict(name="Najd Home Furnishing", contact_name="Sara Al-Harbi", email="sara@najdhome.example", default_markup_pct=14),
    dict(name="Orchid Retail Group", contact_name="Daniel Okafor", email="logistics@orchidretail.example"),
    dict(name="Bluepeak Medical", contact_name="Hanna Weiss", email="supply@bluepeak.example", default_markup_pct=22,
         notes="Temperature-controlled cargo. Always confirm the reefer set point in writing."),
    dict(name="Tamkeen Contracting", contact_name="Faisal Qureshi", email="faisal@tamkeen.example"),
    dict(name="Lotus Auto Parts", contact_name="Ravi Menon", email="imports@lotusauto.example"),
    dict(name="Verde Foods", contact_name="Lucia Romano", email="lucia@verdefoods.example"),
]  # fmt: skip

LANES = [
    dict(mode="sea", service="FCL", origin="Shanghai", origin_country="China", destination="Jeddah",
         destination_country="Saudi Arabia", equipment="1 x 40HC", commodity="Furniture", weight_kg=11800, incoterm="FOB", cost=2150),
    dict(mode="sea", service="FCL", origin="Ningbo", origin_country="China", destination="Jebel Ali",
         destination_country="United Arab Emirates", equipment="2 x 20GP", commodity="Ceramic tiles", weight_kg=41000, incoterm="FOB", cost=1980),
    dict(mode="air", service="Airport to airport", origin="Mumbai", origin_country="India", destination="Dubai",
         destination_country="United Arab Emirates", commodity="Auto spares", weight_kg=640, volume_cbm=3.1, incoterm="FCA", cost=1420),
    dict(mode="road", service="FTL", origin="Jebel Ali", origin_country="United Arab Emirates", destination="Riyadh",
         destination_country="Saudi Arabia", equipment="13.6m tautliner", commodity="Shop fittings", weight_kg=17500, incoterm="DAP", cost=1650),
    dict(mode="sea", service="LCL", origin="Hamburg", origin_country="Germany", destination="Jeddah",
         destination_country="Saudi Arabia", commodity="Medical equipment", weight_kg=2300, volume_cbm=9.4, incoterm="EXW", cost=1890),
]  # fmt: skip


class _Demo:
    def __init__(self, db: Session):
        self.db = db
        self.rng = random.Random(7)  # the same workspace every time
        self.now = utcnow().replace(second=0, microsecond=0)
        self.today = self.now.date()
        self.partners: dict[str, Partner] = {}
        self.customers: dict[str, Customer] = {}
        self.serial = 0

    # --- people ---

    def people(self) -> None:
        db = self.db
        here = workspaces.create(db, "Northstar Freight").id

        def person(login: str, name: str, role: str) -> User:
            return workspaces.add_person(
                db, here, login=login, name=name, password=PASSWORD, role=role, temporary=False
            ).user

        self.owner = person(LOGIN, "Noor Rahman", "owner")
        self.owner.platform_admin = True
        self.mate = person("layla@purser.example", "Layla Aziz", "operator")
        person("sales@purser.example", "Imran Shah", "sales")
        person("ops@purser.example", "Grace Mendoza", "operations")
        person("accounts@purser.example", "Peter Lim", "accounts")
        person("viewer@purser.example", "Ana Costa", "viewer")
        for row in PARTNERS:
            row = dict(row)
            lanes = [{"origin": o, "destination": d} for o, d in row.pop("lanes")]
            insurance, license_days, number = (
                row.pop("insurance", None),
                row.pop("license_days", None),
                row.pop("license", None),
            )
            partner = Partner(
                **row, lanes=lanes, license_number=number,
                insurance_expires_on=self.today + timedelta(days=insurance) if insurance is not None else None,
                license_expires_on=self.today + timedelta(days=license_days) if license_days is not None else None,
                created_at=self.now - timedelta(days=200),
            )  # fmt: skip
            self.partners[partner.company.split()[0]] = partner
            db.add(partner)
        for row in CUSTOMERS:
            customer = Customer(**row, domain=row["email"].split("@")[1], created_at=self.now - timedelta(days=200))
            self.customers[customer.name.split()[0]] = customer
            db.add(customer)
        self.vip = Label(
            name="Key account", description="Najd Home and Bluepeak", keywords=["najd", "bluepeak"], color="#7a5c00"
        )
        db.add_all([
            self.vip,
            Label(name="Claims", description="Damage, shortage or loss", keywords=["damaged", "claim", "shortage"], color="#9b2c2c"),
            Template(name="Thanks, working on it", body="Thank you for your message. We are checking rates now and will come back to you today."),
            Template(name="Free time explained", body="Free time starts on the day the vessel discharges. Once it ends the terminal charges for each day until the container leaves."),
        ])  # fmt: skip
        company = settings_store.company(db)
        company.company_name = "Northstar Freight"
        company.signature_name, company.signature_title = "Noor Rahman", "Freight desk"
        company.address, company.phone = "Office 1204, Marina Tower\nDubai, United Arab Emirates", "+971 4 555 0100"
        company.tax_number = "100555000100003"
        company.payment_details = "Northstar Freight\nExample Bank, Dubai\nIBAN AE00 0000 0000 0000 0000 000"
        settings_store.save_company(db, company)
        db.flush()

    # --- mail ---

    def thread(self, subject: str, *, person: Customer | Partner, category: str, hours: float, **values: Any) -> Thread:
        at = self.now - timedelta(hours=hours)
        values = {"state": "open", "needs_reply": True, "ai_confidence": 0.94} | values
        side = {"customer": person} if isinstance(person, Customer) else {"partner": person}
        thread = Thread(
            subject=subject, category=category, contact_name=person.contact_name, contact_email=person.email, message_count=0,
            last_message_at=at, created_at=at, **side, **values,
        )  # fmt: skip
        self.db.add(thread)
        self.db.flush()
        return thread

    def mail(
        self,
        thread: Thread,
        body: str,
        *,
        hours: float,
        out: bool = False,
        html: Optional[str] = None,
        source: Optional[str] = None,
    ) -> Message:
        self.serial += 1
        at = self.now - timedelta(hours=hours)
        ref = f"<demo-{self.serial}@{'purser' if out else 'sender'}.example>"
        message = Message(
            thread=thread, direction="out" if out else "in", message_ref=ref, body_text=body.strip(), body_html=html, sent_at=at,
            from_name="Noor Rahman" if out else thread.contact_name, from_email=US if out else thread.contact_email,
            to_emails=[thread.contact_email if out else US], subject=thread.subject if thread.message_count == 0 else f"Re: {thread.subject}",
            source=source or ("user" if out else "mailbox"),
        )  # fmt: skip
        self.db.add(message)
        thread.root_ref = thread.root_ref or ref
        thread.message_count += 1
        thread.preview = " ".join(body.split())[:300]
        thread.last_message_at = max(at, thread.last_message_at)
        if out:
            thread.last_outbound_at = at
            thread.needs_reply = False
        else:
            thread.last_inbound_at = at
            if thread.needs_reply:
                thread.reply_due_at = at + timedelta(hours=4)
        self.db.flush()
        return message

    def pdf(self, name: str, title: str, lines: list[str], **links: Any):
        from PIL import Image, ImageDraw, ImageFont

        page = Image.new("RGB", (1240, 1754), "white")
        draw = ImageDraw.Draw(page)
        draw.text((90, 90), title, fill="black", font=ImageFont.load_default(44))
        for i, line in enumerate(lines):
            draw.text((90, 200 + i * 46), line, fill="black", font=ImageFont.load_default(26))
        out = io.BytesIO()
        page.save(out, "PDF", resolution=150)
        file = files.store(
            self.db,
            filename=name,
            data=out.getvalue(),
            content_type="application/pdf",
            source=links.pop("source", "email"),
            **links,
        )
        file.text = "\n".join([title, *lines])
        return file

    # --- quotes ---

    def quote(
        self, customer: Customer, lane: dict, *, days: float, stage: str, thread: Optional[Thread] = None, **values: Any
    ) -> Quote:
        fields = {k: v for k, v in lane.items() if k != "cost"} | values
        at = self.now - timedelta(days=days)
        meta = {
            k: {"source": "email", "confidence": 0.9, "verified": stage != "new"}
            for k in fields
            if k in ("weight_kg", "origin", "destination", "commodity", "equipment")
        }
        fields.setdefault("field_meta", meta)
        quote = Quote(
            ref=next_ref(self.db, "Q"), stage=stage, customer=customer, contact_name=customer.contact_name, contact_email=customer.email,
            owner=self.owner if self.rng.random() < 0.6 else self.mate, thread=thread, created_at=at, **fields,
        )  # fmt: skip
        self.db.add(quote)
        self.db.flush()
        if thread:
            thread.quote_id = quote.id
        record(
            self.db, "quote", quote.id, "created", f"Created {quote.ref} from email", Actor.agent("triage")
        ).created_at = at
        return quote

    def ask(
        self,
        quote: Quote,
        partner: Partner,
        *,
        days: float,
        status: str = "sent",
        answered_after: Optional[float] = None,
    ) -> RateRequest:
        sent = self.now - timedelta(days=days)
        request = RateRequest(
            quote=quote, partner=partner, status=status, sent_at=sent, respond_by=sent + timedelta(hours=24), created_at=sent,
            responded_at=sent + timedelta(hours=answered_after) if answered_after else None,
            viewed_at=sent + timedelta(hours=1) if status in ("viewed", "answered") else None,
        )  # fmt: skip
        self.db.add(request)
        self.db.flush()
        return request

    def offer(
        self, request: RateRequest, lines: list[tuple[str, float]], *, currency="USD", source="portal", **values: Any
    ) -> Offer:
        offer = Offer(
            quote=request.quote, partner=request.partner, rate_request_id=request.id, source=source, currency=currency,
            lines=[{"label": label, "amount": amount} for label, amount in lines], total=round(sum(a for _, a in lines), 2),
            created_at=request.responded_at or self.now, **{"valid_until": self.today + timedelta(days=12)} | values,
        )  # fmt: skip
        self.db.add(offer)
        self.db.flush()
        text = f"{request.partner.company} offered {currency} {offer.total:,.2f}"
        record(
            self.db, "quote", request.quote_id, "offer", text, Actor.partner(request.partner)
        ).created_at = offer.created_at
        return offer

    def price(self, quote: Quote, offer: Offer, markup: float, *, days: float) -> None:
        company = settings_store.company(self.db)
        cost = settings_store.convert(company, offer.total, offer.currency, "USD")
        quote.selected_offer = offer
        quote.cost_total, quote.sell_total = cost, round(cost * (1 + markup / 100), 0)
        quote.sell_lines = [{"label": "Freight and handling, all in", "amount": quote.sell_total}]
        quote.sent_at = self.now - timedelta(days=days)
        quote.valid_until = self.today + timedelta(days=10)

    # --- the last three months, for reports and scorecards ---

    def history(self) -> None:
        by_lane = {
            "Shanghai": ("Gulf", "Eastwind", "Harbour"), "Ningbo": ("Gulf", "Eastwind"), "Mumbai": ("Skybridge", "Eastwind"),
            "Jebel Ali": ("Desert", "Harbour"), "Hamburg": ("Harbour", "Gulf"),
        }  # fmt: skip
        speed = {"Gulf": 3, "Eastwind": 9, "Skybridge": 4, "Harbour": 16, "Desert": 26}
        customers = list(self.customers.values())
        for i in range(34):
            rng, lane = self.rng, LANES[i % len(LANES)]
            days = 88 - i * 2.3
            quote = self.quote(customers[(i * 5 + i // 6) % len(customers)], lane, days=days, stage="quoted")
            offers = []
            for name in by_lane[lane["origin"]]:
                if rng.random() < {"Desert": 0.3, "Harbour": 0.25}.get(name, 0.08):
                    self.ask(quote, self.partners[name], days=days - 0.1, status="closed")
                    continue
                request = self.ask(
                    quote,
                    self.partners[name],
                    days=days - 0.1,
                    status="answered",
                    answered_after=speed[name] * rng.uniform(0.6, 1.5),
                )
                cost = round(lane["cost"] * rng.uniform(0.9, 1.18) * (0.96 if name == "Gulf" else 1), -1)
                offers.append(self.offer(request, [("Freight", cost), ("Terminal handling", 180)], transit_days=rng.randint(3, 28),
                                         free_days=10, valid_until=self.today - timedelta(days=int(days) - 14)))  # fmt: skip
            if not offers:
                quote.stage, quote.lost_reason, quote.decided_at = (
                    "lost",
                    "No capacity",
                    self.now - timedelta(days=days - 2),
                )
                continue
            best = min(offers, key=lambda o: o.total)
            self.price(quote, best, rng.choice([9, 11, 13, 15, 18]), days=days - rng.uniform(0.2, 1.6))
            quote.valid_until = (self.now - timedelta(days=days - 12)).date()
            decided = self.now - timedelta(days=days - rng.uniform(2, 5))
            won = rng.random() < 0.58
            quote.stage, quote.decided_at = ("won" if won else "lost"), decided
            if not won:
                quote.lost_reason = rng.choice(
                    ["Price too high", "Price too high", "Too slow", "Customer cancelled", "Chose another forwarder"]
                )
            for request in quote.rate_requests:
                request.outcome = "won" if won and request.partner_id == best.partner_id else "lost"
            if won:
                self.past_shipment(quote, best, decided)

    def past_shipment(self, quote: Quote, offer: Offer, booked: datetime) -> None:
        rng = self.rng
        shipment = shipments.create_from_quote(self.db, quote, SYSTEM)
        shipment.created_at = booked
        transit = {"sea": 24, "air": 3, "road": 4}[shipment.mode]
        etd = (booked + timedelta(days=4)).date()
        shipments.update(self.db, shipment, {"etd": etd, "eta": etd + timedelta(days=transit)}, SYSTEM)
        inland = 3 if shipment.mode == "sea" else 1
        slow = offer.partner.company.startswith(("Harbour", "Eastwind", "Desert"))
        late = rng.choice([0, 0, 1, 2, 3] if slow else [-1, 0, 0, 0, 0, 0, 2])
        plan = [("booked", 0), ("picked_up", 3), ("departed", 4), ("arrived", 4 + transit + late), ("customs_cleared", 3 + inland + transit + late),
                ("out_for_delivery", 4 + inland + transit + late), ("delivered", 4 + inland + transit + late)]  # fmt: skip
        have = {m.code for m in shipment.milestones}
        for code, after in plan:
            when = booked + timedelta(days=after)
            if code in have and when < self.now - timedelta(hours=6):
                shipments.complete_milestone(self.db, shipment, code, done_at=when, actor=Actor.user(self.owner))
        delivered = shipment.status == "delivered"
        for slot in shipment.documents:
            if delivered or slot.doc_type != "proof_of_delivery":
                slot.status = "verified"
        if delivered:
            extra = [{"label": "Detention", "amount": 240.0}] if rng.random() < 0.25 else []
            number = f"{offer.partner.company[:2].upper()}-{4100 + shipment.id}"
            invoice = invoices.create(
                self.db, partner=offer.partner, number=number, currency=offer.currency, lines=[*offer.lines, *extra], shipment=shipment,
                issued_on=shipment.delivered_at.date(), source="email", actor=Actor.partner(offer.partner),
            )  # fmt: skip
            invoice.created_at = shipment.delivered_at
            if not extra:
                invoice.status, invoice.paid_at = "paid", min(self.now, shipment.delivered_at + timedelta(days=10))

    # --- what is on the desk today ---

    def desk(self) -> None:
        db, p, c = self.db, self.partners, self.customers

        # 1. A fresh request with gaps: the intake agent has drafted the question.
        t = self.thread("Quote needed - tiles from Foshan", person=c["Tamkeen"], category="quote_request", hours=1.2,
                        summary="Wants two 20ft containers of tiles moved from Foshan to Riyadh. No weight or ready date given.")  # fmt: skip
        self.mail(t, "Hello,\n\nWe have an order of porcelain tiles coming from Foshan to our site in Riyadh, we think 2 x 20ft.\n"
                     "Can you give us a door price including customs?\n\nRegards,\nFaisal", hours=1.2)  # fmt: skip
        q = self.quote(c["Tamkeen"], {}, days=0.05, stage="new", thread=t, mode="sea", service="FCL", origin="Foshan", origin_country="China",
                       destination="Riyadh", destination_country="Saudi Arabia", equipment="2 x 20GP", commodity="Porcelain tiles",
                       due_at=self.now + timedelta(hours=3),
                       field_meta={
                           "origin": {"source": "email", "confidence": 0.97, "evidence": "coming from Foshan", "verified": False},
                           "destination": {"source": "email", "confidence": 0.95, "evidence": "our site in Riyadh", "verified": False},
                           "equipment": {"source": "email", "confidence": 0.62, "evidence": "we think 2 x 20ft", "verified": False},
                           "commodity": {"source": "email", "confidence": 0.98, "evidence": "porcelain tiles", "verified": False},
                       })  # fmt: skip
        outbox.queue(db, author="intake", kind="missing_info", title="Ask Faisal Qureshi for weight and ready date", to=[t.contact_email],
                     subject="Re: Quote needed - tiles from Foshan", thread=t, quote=q, reason="Vendors cannot price this without the weight and the ready date.",
                     dedupe_key=f"missing_info:{q.id}:1",
                     body="Dear Faisal,\n\nThank you for your request. To price this properly we need two details:\n\n- Total gross weight\n- Date the cargo is ready\n\n"
                          "As soon as we have these we will come back with a door price including customs.\n\nKind regards,\nNoor Rahman\nNorthstar Freight")  # fmt: skip

        # 2. Offers are in and waiting to be compared.
        t = self.thread("RFQ: 1x40HC Shanghai - Jeddah, sofas", person=c["Najd"], category="quote_request", hours=26, label=self.vip, assignee=self.owner,
                        priority="urgent", unread=False, summary="One 40HC of sofas, FOB Shanghai to Jeddah port, ready next week. Wants an answer today.")  # fmt: skip
        body = ("Dear Noor,\n\nPlease quote 1 x 40HC, sofas, 9,400 kg, FOB Shanghai to Jeddah port. Cargo ready on {ready}.\n"
                "We need your best rate by today, another forwarder has already answered.\n\nBest,\nSara Al-Harbi").format(ready=f"{self.today + timedelta(days=8):%d %B}")  # fmt: skip
        self.mail(
            t,
            body,
            hours=26,
            html="<div style='font-family:Arial'>"
            + body.replace("\n", "<br>")
            + "<br><br><b style='color:#0a5'>Najd Home Furnishing</b><br><small>Riyadh, King Fahd Road</small></div>",
        )
        self.mail(
            t,
            "Dear Sara,\n\nThank you. We have our partners pricing this now and you will have an answer today.\n\nNoor",
            hours=25,
            out=True,
        )
        self.mail(t, "Thanks Noor. If you can keep it under USD 2,600 we can confirm right away.\n\nSara", hours=3)
        t.needs_reply, t.reply_due_at = True, self.now + timedelta(hours=1)
        q = self.quote(c["Najd"], LANES[0], days=1.08, stage="sourcing", thread=t, commodity="Sofas", weight_kg=9400, due_at=self.now + timedelta(hours=2),
                       ready_on=self.today + timedelta(days=8))  # fmt: skip
        q.owner = self.owner
        r = self.ask(q, p["Gulf"], days=1, status="answered", answered_after=2.5)
        self.offer(
            r,
            [("Ocean freight", 1840), ("Origin charges", 210), ("Documentation", 65)],
            transit_days=24,
            free_days=14,
            carrier="Gulf Line",
            routing="Direct",
        )
        r = self.ask(q, p["Eastwind"], days=1, status="answered", answered_after=7)
        self.offer(r, [("Ocean freight", 1620), ("Origin charges", 260)], source="email", needs_review=True, transit_days=31, free_days=7,
                   carrier="Orient Star", routing="Via Port Klang", evidence="All in USD 1,880 per 40HC, 31 days via Port Klang, 7 days free")  # fmt: skip
        r = self.ask(q, p["Harbour"], days=1, status="answered", answered_after=19)
        self.offer(
            r,
            [("Seefracht / Ocean freight", 1990), ("THC", 175)],
            currency="EUR",
            transit_days=27,
            free_days=10,
            carrier="Nordhaf",
        )

        # 3. Still waiting for vendors: the chaser has a reminder ready.
        t = self.thread("Air freight Mumbai to Dubai, 640 kg", person=c["Lotus"], category="quote_request", hours=20, state="waiting", unread=False,
                        summary="640 kg of auto spares by air, Mumbai to Dubai.")  # fmt: skip
        self.mail(
            t,
            "Hi team,\n\nPlease share your air rate for 640 kg / 3.1 cbm of brake parts, BOM to DXB, FCA. Ready now.\n\nRavi",
            hours=20,
        )
        self.mail(t, "Hi Ravi,\n\nOn it. You will hear from us tomorrow morning.\n\nLayla", hours=19, out=True)
        q = self.quote(
            c["Lotus"],
            LANES[2],
            days=0.8,
            stage="sourcing",
            thread=t,
            commodity="Brake parts",
            due_at=self.now + timedelta(hours=5),
        )
        late = self.ask(q, p["Skybridge"], days=0.7, status="viewed")
        self.ask(q, p["Eastwind"], days=0.7)
        outbox.queue(db, author="rate_chaser", kind="rate_reminder", title="Remind Skybridge Cargo about " + q.ref, to=[p["Skybridge"].email],
                     subject=f"Reminder: rate request {q.ref}, Mumbai to Dubai", quote=q, partner=p["Skybridge"], rate_request=late,
                     reason="They opened the request 16 hours ago and have not answered.", dedupe_key=f"rate_reminder:{late.id}:1",
                     body="Dear Anita,\n\nCould you still price this one for us? It is 640 kg of brake parts, Mumbai to Dubai, ready now. "
                          "If it does not suit you, a quick decline helps us too.\n\nKind regards,\nNoor Rahman")  # fmt: skip

        # 4. Quotes with customers.
        for name, lane, days, markup, viewed in (
            ("Orchid", LANES[1], 3.2, 12, True),
            ("Verde", LANES[3], 1.1, 16, False),
        ):
            q = self.quote(c[name], lane, days=days + 1, stage="quoted")
            r = self.ask(
                q, p["Gulf" if lane is LANES[1] else "Desert"], days=days + 0.9, status="answered", answered_after=4
            )
            self.price(
                q,
                self.offer(r, [("Freight", lane["cost"]), ("Handling", 140)], transit_days=20, free_days=10),
                markup,
                days=days,
            )
            q.viewed_at = self.now - timedelta(days=days - 0.5) if viewed else None

        # 5. A supply request: vendors and dealers quoting goods, not freight.
        q = self.quote(c["Tamkeen"], {}, days=0.6, stage="sourcing", kind="supply", destination="Riyadh", destination_country="Saudi Arabia",
                       items=[{"description": "Porcelain floor tile 60x60, matt grey", "sku": "PT-6060-G", "quantity": 1800, "unit": "m2"},
                              {"description": "Tile adhesive C2TE, 20 kg bag", "sku": None, "quantity": 420, "unit": "bag"}])  # fmt: skip
        self.ask(q, p["Al"], days=0.5, status="viewed")
        r = self.ask(q, p["Pacific"], days=0.5, status="answered", answered_after=5)
        self.offer(
            r,
            [("Floor tile 60x60, 1800 m2", 11340), ("Adhesive, 420 bags", 2310)],
            transit_days=21,
            notes="Ex-works Foshan. Sample can be sent by courier.",
        )

        self.rate_sheets()
        self.live_shipments()
        self.other_mail()

    def rate_sheets(self) -> None:
        """One in use, and one that came by mail and waits to be looked at."""
        import openpyxl

        def sheet(name: str, tabs: dict[str, list[list[Any]]], partner: Partner, source: str) -> RateSheet:
            book = openpyxl.Workbook()
            book.remove(book.active)
            for title, rows in tabs.items():
                tab = book.create_sheet(title)
                for row in rows:
                    tab.append(row)
            out = io.BytesIO()
            book.save(out)
            kind = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            links = {
                "content_type": kind,
                "source": "mailbox" if source == "email" else "user",
                "partner_id": partner.id,
            }
            file = files.store(self.db, filename=name, data=out.getvalue(), **links)
            row = rates.add(self.db, partner, file, source=source, actor=Actor.agent("rate_finder"))
            row.valid_from, row.valid_until = self.today - timedelta(days=60), self.today + timedelta(days=45)
            return row

        head = [
            "POL",
            "POD",
            "20GP",
            "40GP",
            "40HC",
            "BAF 20",
            "BAF 40",
            "THC",
            "Docs per B/L",
            "T/T days",
            "Free time",
            "Agent code",
            "Remarks",
        ]
        gulf = sheet(
            "Gulf Line contract rates.xlsx",
            {
                "Asia to Gulf": [
                    ["GULF LINE SHIPPING"],
                    ["All rates in USD"],
                    [],
                    head,
                    ["Shanghai / Ningbo", "Jeddah", 1040, 1690, 1840, 110, 210, 165, 45, "22-25", 14, "GA1", None],
                    [None, "Jebel Ali", 880, 1420, 1540, 110, 210, 150, 45, "18-20", 7, "GA1", None],
                    ["Shenzhen", "Jeddah", 1090, 1760, 1910, 110, 210, 165, 45, "24-26", 14, "GA2", "Subject to space"],
                    ["Mumbai", "Jebel Ali", 420, 640, "on request", 60, 120, 140, 45, 5, 7, "GA3", None],
                    ["Non-stackable and hazardous cargo on request."],
                ],
                "Surcharges": [
                    ["Surcharge", "Amount", "Per", "Currency"],
                    ["Congestion surcharge", 100, "container", "USD"],
                    ["Telex release", 35, "B/L", "USD"],
                    ["ISPS", "8 to 14", "container", "USD"],
                ],
            },
            self.partners["Gulf"],
            "user",
        )
        rates.update(self.db, gulf, {"status": "active"}, Actor.user(self.owner))
        sheet(
            "Skybridge air rates.xlsx",
            {
                "Ex India": [
                    ["Air freight, rates in USD per kg"],
                    ["Origin", "Destination", "Min", "N", "+45", "+100", "+500", "Fuel per kg", "AWB fee"],
                    ["BOM", "DXB", 65, 2.4, 2.1, 1.85, 1.62, 0.35, 25],
                    ["DEL", "DXB", 70, 2.6, 2.25, 1.95, 1.7, 0.35, 25],
                    ["BOM", "RUH", 80, 3.1, 2.8, 2.45, 2.2, 0.35, 25],
                ]
            },
            self.partners["Skybridge"],
            "email",
        )
        # fmt: skip

    def live(
        self,
        customer: str,
        partner: str,
        lane: dict,
        *,
        done: dict[str, float],
        eta: int,
        cost: list[tuple[str, float]],
        sell: float,
        **values: Any,
    ) -> Shipment:
        """done: step -> days ago."""
        fields = {k: v for k, v in lane.items() if k != "cost"} | values
        fields |= {"eta": self.today + timedelta(days=eta), "cost_lines": [{"label": a, "amount": b} for a, b in cost],
                   "cost_total": sum(b for _, b in cost), "sell_total": sell}  # fmt: skip
        shipment = shipments.create(
            self.db,
            fields=fields,
            customer=self.customers[customer],
            partner=self.partners[partner],
            owner=self.owner,
            actor=SYSTEM,
        )
        for code, days in done.items():
            shipments.complete_milestone(
                self.db, shipment, code, done_at=self.now - timedelta(days=days), actor=Actor.user(self.owner)
            )
        return shipment

    def documents(self, shipment: Shipment, *kinds: str) -> None:
        for slot in shipment.documents:
            if slot.doc_type in kinds:
                label = slot.doc_type.replace("_", " ").title()
                lines = [f"Reference: {shipment.ref}", f"Shipper: {shipment.shipper or 'Shipper'}", f"Consignee: {shipment.consignee or ''}",
                         f"Goods: {shipment.commodity}", f"Gross weight: {shipment.weight_kg:,.0f} kg", f"Container: {shipment.container_no or '-'}"]  # fmt: skip
                slot.file = self.pdf(f"{label} {shipment.ref}.pdf", label.upper(), lines, shipment_id=shipment.id)
                slot.file.doc_type, slot.status = slot.doc_type, "verified"

    def tracked(self, shipment: Shipment) -> None:
        """What a connected shipping line would have reported. The connection is off, so nobody is really asked."""
        line = Connection(kind="carrier", name="Gulf Line tracking", active=False, topics=[], failures=0,
                          config={"provider": "dcsa", "carrier": "Gulf Line", "header_name": "X-Api-Key", "host": "api.gulfline.example"})  # fmt: skip
        self.db.add(line)
        self.db.flush()
        steps = [
            ("EQUIPMENT", "GTIN", "ACT", -22, "CNSHA", None),
            ("EQUIPMENT", "LOAD", "ACT", -21, "CNSHA", "Gulf Pearl"),
            ("TRANSPORT", "DEPA", "ACT", -20, "CNSHA", "Gulf Pearl"),
            ("TRANSPORT", "ARRI", "ACT", -11, "SGSIN", "Gulf Pearl"),
            ("TRANSPORT", "DEPA", "ACT", -10, "SGSIN", "Gulf Pearl"),
            ("TRANSPORT", "ARRI", "EST", 4, "SAJED", "Gulf Pearl"),
        ]
        events = [
            carriers.read(
                {
                    "eventType": kind,
                    "transportEventTypeCode" if kind == "TRANSPORT" else "equipmentEventTypeCode": code,
                    "eventClassifierCode": sure,
                    "eventDateTime": f"{self.today + timedelta(days=ahead)}T09:00:00+00:00",
                    "eventCreatedDateTime": f"{self.today}T05:00:00Z",
                    "equipmentReference": shipment.container_no if kind == "EQUIPMENT" else None,
                    "transportCall": {
                        "UNLocationCode": port,
                        "modeOfTransport": "VESSEL",
                        "exportVoyageNumber": "121W",
                        "vessel": {"vesselName": vessel},
                    },
                }
            )
            for kind, code, sure, ahead, port, vessel in steps
        ]
        row = Tracking(shipment_id=shipment.id, connection_id=line.id, checked_at=self.now - timedelta(minutes=50), said={},
                       events=sorted(events, key=lambda e: e["at"], reverse=True))  # fmt: skip
        self.db.add(row)
        self.db.flush()
        carriers.apply(self.db, shipment, row, events, "Gulf Line")

    def live_shipments(self) -> None:
        db, c, p = self.db, self.customers, self.partners
        # Free time about to run out.
        s1 = self.live("Orchid", "Gulf", LANES[1], done={"booked": 34, "picked_up": 31, "departed": 29, "arrived": 6}, eta=-6, cost=[("Freight", 1980), ("Handling", 140)],
                       sell=2460, container_no="MSCU6639870, TGHU7712540", bl_no="GLSNGB240917", vessel="Gulf Horizon 118W", free_days=7, demurrage_per_day=95,
                       etd=self.today - timedelta(days=29), carrier="Gulf Line", shipper="Ningbo Ceramics Co", consignee="Orchid Retail Group", customer_ref="PO-88142")  # fmt: skip
        self.documents(s1, "commercial_invoice", "packing_list", "bill_of_lading")
        # Held at customs.
        s2 = self.live("Bluepeak", "Red", LANES[4], done={"booked": 40, "picked_up": 37, "departed": 33, "arrived": 4}, eta=-4, cost=[("Freight", 1890), ("Clearance", 220)],
                       sell=2680, container_no="HLXU2008419", bl_no="HGHAM55102", vessel="Elbe Trader 44E", free_days=10, demurrage_per_day=110, carrier="Nordhaf",
                       etd=self.today - timedelta(days=33), shipper="Weiss Medizintechnik", consignee="Bluepeak Medical", temperature="+2 to +8 C")  # fmt: skip
        self.documents(s2, "commercial_invoice", "bill_of_lading")
        s2.status, s2.exception, s2.exception_at = (
            "customs",
            "Held at customs: HS code on the invoice does not match the declaration",
            self.now - timedelta(hours=9),
        )
        s2.exception_kind = "customs"
        record(db, "shipment", s2.id, "exception", s2.exception, Actor.partner(p["Red"])).created_at = s2.exception_at
        # At sea, arriving soon with papers missing.
        s3 = self.live("Najd", "Gulf", LANES[0], done={"booked": 25, "picked_up": 22, "departed": 20}, eta=4, cost=[("Ocean freight", 1840), ("Origin charges", 210)],
                       sell=2390, container_no="CSQU3054383", bl_no="GLSSHA241122", vessel="Gulf Pearl 121W", free_days=14, demurrage_per_day=90, carrier="Gulf Line",
                       etd=self.today - timedelta(days=20), shipper="Shanghai Comfort Furniture", consignee="Najd Home Furnishing", customer_ref="NHF-2207")  # fmt: skip
        self.documents(s3, "commercial_invoice")
        subject, body = shipments.document_request_email(db, s3)
        outbox.queue(db, author="document_chaser", kind="document_request", title=f"Ask for missing documents on {s3.ref}", to=[c["Najd"].email], subject=subject,
                     body=body, shipment=s3, reason="It arrives in 4 days and customs needs these papers.", dedupe_key=f"document_request:{s3.id}:1")  # fmt: skip
        self.tracked(s3)
        # On the road, until the truck gave up.
        self.documents(
            s4 := self.live("Verde", "Desert", LANES[3], done={"booked": 3, "picked_up": 1.5, "departed": 1.2}, eta=1, cost=[("Freight", 6100)], sell=7050, currency="SAR",
                      vessel="Truck RUH 4471", etd=self.today - timedelta(days=1), shipper="Verde Foods FZE", consignee="Verde Foods Riyadh"),
            "commercial_invoice", "packing_list")  # fmt: skip
        disruptions.mark(
            db,
            s4,
            "vehicle",
            "“The truck broke down before the border, the repair takes until tomorrow noon.”",
            Actor.agent("disruption_watch"),
        )
        # Booked, with the first cut-off tomorrow.
        s5 = self.live("Tamkeen", "Gulf", LANES[0], done={"booked": 1}, eta=27, cost=[("Ocean freight", 1910), ("Origin charges", 210)], sell=2480,
                       booking_no="GLB7741205", vessel="Gulf Crest 124W", carrier="Gulf Line", etd=self.today + timedelta(days=4))  # fmt: skip
        s5.cutoffs = {
            code: {"due_on": (self.today + timedelta(days=ahead)).isoformat(), "due_time": at, "source": "email", "evidence": words}
            for code, ahead, at, words in (("si", 1, "17:00", "SI cut-off"), ("vgm", 2, "12:00", "VGM cut-off"), ("cy", 3, "18:00", "CY closing"))
        }  # fmt: skip
        self.live(
            "Lotus",
            "Skybridge",
            LANES[2],
            done={"booked": 0.5},
            eta=3,
            cost=[("Air freight", 1420)],
            sell=1690,
            bl_no="176-55012345",
            etd=self.today + timedelta(days=2),
        )

        # A vendor bill that does not match the agreed price.
        bill = self.pdf(
            "GLS-20931.pdf",
            "INVOICE GLS-20931",
            ["Freight 1,980.00", "Handling 140.00", "Congestion surcharge 260.00", "Total USD 2,380.00"],
            doc_type="vendor_invoice",
        )
        wrong = invoices.create(db, partner=p["Gulf"], number="GLS-20931", currency="USD", shipment=s1, file=bill, source="email", actor=Actor.partner(p["Gulf"]),
                                issued_on=self.today - timedelta(days=1), lines=[{"label": "Freight", "amount": 1980.0}, {"label": "Handling", "amount": 140.0}, {"label": "Congestion surcharge", "amount": 260.0}])  # fmt: skip
        subject, body = invoices.dispute_email(db, wrong)
        outbox.queue(db, author="invoice_auditor", kind="invoice_dispute", title="Query invoice GLS-20931 with Gulf Line Shipping", to=[p["Gulf"].email], subject=subject,
                     body=body, shipment=s1, partner=p["Gulf"], invoice=wrong, reason="It has a USD 260.00 congestion surcharge that was not in their offer.",
                     dedupe_key=f"invoice_dispute:{wrong.id}")  # fmt: skip

        # "Where is my shipment?", with the answer drafted.
        t = self.thread(
            "Status of PO-88142?",
            person=c["Orchid"],
            category="status_check",
            hours=2.1,
            shipment=s1,
            summary="Asks when PO-88142 will be delivered.",
        )
        self.mail(t, "Hello,\n\nAny news on PO-88142? Our store team is asking when to expect it.\n\nDaniel", hours=2.1)
        subject, body = shipments.status_email(db, s1)
        outbox.queue(db, author="status_responder", kind="status_update", title=f"Answer Daniel Okafor about {s1.ref}", to=[t.contact_email], subject=f"Re: {t.subject}",
                     body=body, thread=t, shipment=s1, reason="They asked for the status and the milestones on file answer it.", dedupe_key=f"status:{t.id}:1")  # fmt: skip
        t = self.thread(f"Customs hold {s2.ref}", person=p["Red"], category="customs", hours=9, shipment=s2, priority="urgent",
                        summary="The broker needs a corrected invoice: the HS code does not match the declaration.")  # fmt: skip
        self.mail(t, "Dear Noor,\n\nCustoms stopped this one. The invoice says HS 9018.90, the declaration says 9018.19. Please send a corrected invoice today, "
                     "storage starts on Sunday.\n\nOmar", hours=9)  # fmt: skip

    def other_mail(self) -> None:
        p, c = self.partners, self.customers
        # Someone posing as a vendor to change the bank account.
        t = self.thread("URGENT: updated bank details for payment", person=p["Gulf"], category="invoice", hours=5, priority="urgent",
                        summary="Claims to be Gulf Line and asks to pay into a new bank account.",
                        warnings=[{"kind": "lookalike_domain", "message": "The address gulf1ine.example looks like gulfline.example, a vendor you know, but is not the same."},
                                  {"kind": "bank_change", "message": "It asks you to pay into a different bank account. Call the vendor on a number you already have before paying."}])  # fmt: skip
        t.partner, t.contact_name, t.contact_email = None, "Gulf Line Accounts", "accounts@gulf1ine.example"
        self.mail(
            t,
            "Dear customer,\n\nOur bank account has changed due to audit. Kindly pay all open invoices to the new account below and send confirmation today.\n\nAccounts",
            hours=5,
        )
        t = self.thread(
            "Two cartons damaged on delivery",
            person=c["Orchid"],
            category="question",
            hours=30,
            summary="Reports two crushed cartons and asks how to claim.",
        )
        self.mail(
            t,
            "Hi,\n\nTwo cartons arrived crushed on Tuesday. What do you need from us to make a claim?\n\nDaniel",
            hours=30,
        )
        # The same customer on WhatsApp: several short messages, one of them spoken.
        t = self.thread("Daniel on WhatsApp", person=c["Orchid"], category="quote_request", hours=0.6,
                        summary="Wants a rate for one 40HC of shop shelving from Ningbo to Jebel Ali, ready next week.")  # fmt: skip
        chat = channels.whatsapp_address("971500000142")
        t.contact_email = chat
        for ago, text in (
            (0.65, "Hi, good morning"),
            (0.64, "Voice message: We have one forty high cube of shop shelving from Ningbo to Jebel Ali. Can you give me a rate please?"),
            (0.62, "ready next week"),
        ):  # fmt: skip
            message = self.mail(t, text, hours=ago, source="whatsapp")
            message.subject, message.to_emails = "", [channels.whatsapp_address("97145550100")]
        t = self.thread("Rate sheet for next month", person=p["Skybridge"], category="other", hours=50, state="done", needs_reply=False, unread=False,
                        priority="low", summary="General air rate sheet for next month.")  # fmt: skip
        self.mail(
            t,
            "Dear partner,\n\nPlease find our tariff for next month. Fuel stays at the current level.\n\nAnita",
            hours=50,
        )
        t = self.thread("Pickup moved to Thursday", person=c["Verde"], category="question", hours=70, state="snoozed", needs_reply=False, unread=False,
                        snoozed_until=self.now + timedelta(days=1), summary="The next pickup moves to Thursday.")  # fmt: skip
        self.mail(t, "Hello, the next pickup has to move to Thursday. Same time and place.\n\nLucia", hours=70)


def build(db: Session) -> None:
    demo = _Demo(db)
    demo.people()
    demo.history()
    demo.desk()
    db.flush()
    here = tenancy.required(db)
    _let_the_agents_work(demo)
    _second_client(db, demo.owner, demo.partners)
    tenancy.use(db, here)


def _let_the_agents_work(demo: _Demo) -> None:
    """The real agents on the demo data, so Approvals shows what they would really write."""
    from app.automation import quoting

    db, soon = demo.db, demo.today + timedelta(days=9)
    # A complete request that nobody has touched: the rate buyer picks vendors.
    demo.quote(
        demo.customers["Orchid"], LANES[4], days=0.1, stage="new", ready_on=soon, due_at=demo.now + timedelta(hours=6)
    )
    # All offers are in: the price builder writes the quote.
    quote = demo.quote(demo.customers["Bluepeak"], LANES[2], days=0.9, stage="sourcing", ready_on=soon, commodity="Lab instruments",
                       due_at=demo.now + timedelta(hours=4))  # fmt: skip
    for name, freight, transit in (("Skybridge", 1310, 2), ("Eastwind", 1240, 5)):
        request = demo.ask(quote, demo.partners[name], days=0.8, status="answered", answered_after=6)
        demo.offer(request, [("Air freight", freight), ("Terminal handling", 145)], transit_days=transit)
    db.execute(update(Quote).values(updated_at=utcnow() - timedelta(hours=1)))
    db.expire_all()
    quoting.rate_buyer(db)
    quoting.price_builder(db)
    _bill_the_customers(demo)


def _bill_the_customers(demo: _Demo) -> None:
    """Delivered jobs: the older ones paid, one late, and the newest prepared by the agent."""
    db, actor = demo.db, Actor.user(demo.owner)
    done = db.scalars(select(Shipment).where(Shipment.status == "delivered").order_by(Shipment.delivered_at)).all()
    done = [x for x in done if x.quote and x.quote.sell_total and x.customer]
    for n, shipment in enumerate(done[:-1]):
        row = receivables.prepare(db, shipment=shipment, actor=actor)
        receivables.issue(db, row, actor)
        since = shipment.delivered_at + timedelta(days=1)
        row.issued_on, row.due_on = since.date(), since.date() + timedelta(days=30)
        row.sent_at = row.created_at = since
        if row.due_on < demo.today and n % 5 != 2:
            row.status, row.paid_on = "paid", row.due_on - timedelta(days=n % 6)
    if done:
        done[-1].delivered_at = demo.now - timedelta(days=1)
    db.flush()
    receivables.prepare_due(db)
    receivables.chase(db, after_days=3, repeat_days=7, max_reminders=3)


def _second_client(db: Session, owner: User, partners: dict[str, Partner]) -> None:
    """Another company on the same installation, to show that the two never meet."""
    copy = [(p.company, p.contact_name, p.email, p.kind) for p in list(partners.values())[:2]]
    login, name = owner.login, owner.name
    client = workspaces.create(db, "Harbourline Motors Trading")
    workspaces.add_person(db, client.id, login=login, name=name, password=None, role="admin")
    workspaces.add_person(
        db,
        client.id,
        login="owner@harbourline.example",
        name="Marta Silva",
        password=PASSWORD,
        role="owner",
        temporary=False,
    )
    # The same vendors as the first company, but its own records of them.
    for company, contact, email, kind in copy:
        db.add(Partner(company=company, contact_name=contact, email=email, kind=kind))
    # A dealer buys and sells goods, so its quotes are about items instead of lanes.
    for company, email in (
        ("Toyo Parts Supply", "sales@toyoparts.example"),
        ("Gulf Tyre House", "orders@gulftyre.example"),
    ):
        db.add(Partner(company=company, email=email, kind="supplier", rating=4))
    buyer = Customer(name="Al Waha Rentals", contact_name="Hamad Nasser", email="fleet@alwaha.example")
    db.add(buyer)
    items = [
        {"description": "Brake pad set, front", "quantity": 40, "unit": "sets"},
        {"description": "All-terrain tyre 265/65 R17", "quantity": 24, "unit": "pcs"},
    ]
    quote = Quote(
        ref=next_ref(db, "Q"),
        kind="supply",
        stage="new",
        customer=buyer,
        contact_name=buyer.contact_name,
        contact_email=buyer.email,
        items=items,
        destination="Dubai",
        destination_country="United Arab Emirates",
        created_at=utcnow() - timedelta(hours=2),
        due_at=utcnow() + timedelta(hours=5),
    )
    db.add(quote)
    db.flush()
    record(db, "quote", quote.id, "created", f"Created {quote.ref}", SYSTEM)


__all__ = ["LOGIN", "PASSWORD", "build"]
