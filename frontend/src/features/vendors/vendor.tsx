import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Mail, MapPin, MessageCircle, MoreHorizontal, Pencil, Phone, Power, Star, StarOff, Trash2, UserRound } from "lucide-react";
import { toast } from "sonner";
import { ApiError, call, client, type S } from "@/api/client";
import { keys, useAction, useCan } from "@/api/hooks";
import { numberIn } from "@/lib/address";
import { fmtDate, plural } from "@/lib/format";
import { MODE, PARTNER_KIND } from "@/lib/labels";
import { Aside, Button, buttonClass, Confirm, CopyButton, Empty, ErrorState, History, IconButton, Menu, MenuItem, MenuSeparator, ModeIcon, PageBody, PageHeader, Panel, Skeleton, SkeletonRows, Tag, Textarea } from "@/ui";
import { RateSheets } from "@/features/rates/vendor-sheets";
import { VendorOffers } from "./offers";
import { Scorecard } from "./scorecard";
import { VendorForm } from "./vendor-form";
import { expiryWords, laneWords } from "./words";

type Vendor = S["PartnerOut"];
const at = (id: number) => ({ params: { path: { partner_id: id } } });

export function VendorPage({ id: given }: { id?: number }) {
  const param = Number(useParams().id);
  const id = given ?? param;
  const vendor = useQuery({ queryKey: [...keys.partners, id], queryFn: () => call(client.GET("/api/v1/partners/{partner_id}", at(id))), enabled: Number.isInteger(id) });
  const events = useQuery({ queryKey: [...keys.partners, id, "events"], queryFn: () => call(client.GET("/api/v1/partners/{partner_id}/events", at(id))), enabled: Number.isInteger(id) });

  if (!Number.isInteger(id) || (vendor.error instanceof ApiError && vendor.error.status === 404))
    return <Empty title="No such vendor" action={<Link to="/vendors" className="link">All vendors</Link>}>They may have been deleted.</Empty>;
  if (vendor.isError) return <ErrorState error={vendor.error} retry={() => void vendor.refetch()} />;
  if (!vendor.data) return <Loading />;
  const v = vendor.data;
  return (
    <>
      <Header vendor={v} />
      <PageBody className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px] lg:gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="min-w-0 space-y-4 lg:space-y-6">
          <Panel title="Track record" flush><Scorecard card={v.scorecard} /></Panel>
          <RateSheets vendorId={id} />
          <VendorOffers id={id} />
          <Panel title="History" className="hidden lg:block">
            {events.isPending ? <SkeletonRows rows={3} className="-m-4" /> : events.isError ? <ErrorState error={events.error} retry={() => void events.refetch()} /> : <History events={events.data} />}
          </Panel>
        </div>
        <Contact vendor={v} />
        <Panel title="History" className="lg:hidden">{events.data ? <History events={events.data} /> : <Skeleton className="h-16" />}</Panel>
      </PageBody>
    </>
  );
}

function Header({ vendor: v }: { vendor: Vendor }) {
  const canEdit = useCan("contacts");
  const navigate = useNavigate();
  const [open, setOpen] = useState<"edit" | "delete" | null>(null);
  const patch = useAction({
    run: (body: S["PartnerPatch"]) => call(client.PATCH("/api/v1/partners/{partner_id}", { ...at(v.id), body })),
    refresh: [keys.partners],
    success: (_, body) => (body.active === false ? `${v.company} is inactive and will not be suggested` : body.active ? `${v.company} is active again` : body.preferred ? "Preferred: suggested first from now on" : "No longer preferred"),
  });
  const remove = useAction({
    // The server keeps vendors that have history, so look at what is left before saying what happened.
    run: async () => {
      await call(client.DELETE("/api/v1/partners/{partner_id}", at(v.id)));
      return call(client.GET("/api/v1/partners/{partner_id}", at(v.id))).then(() => "kept" as const, (e: unknown) => { if (e instanceof ApiError && e.status === 404) return "gone" as const; throw e; });
    },
    onDone: (left) => {
      setOpen(null);
      if (left === "gone") { toast.success(`Deleted ${v.company}`); navigate("/vendors", { replace: true }); }
      else toast(`${v.company} has history, so it was deactivated and kept.`);
    },
    refresh: [[...keys.partners, "list"], [...keys.partners, v.id]],
  });
  return (
    <>
      <PageHeader
        title={<><Link to="/vendors" aria-label="All vendors" className="-ml-1.5 mr-1 inline-grid size-8 place-items-center rounded align-[-4px] text-muted hover:bg-ink/[0.07] hover:text-ink"><ArrowLeft className="size-5" /></Link>{v.company}</>}
        meta={<>
          <span>{PARTNER_KIND[v.kind]}</span>
          {v.modes.length > 0 && <span className="flex items-center gap-1.5">{v.modes.map((m) => <span key={m} className="inline-flex items-center gap-1"><ModeIcon mode={m} />{MODE[m]}</span>)}</span>}
          {v.preferred && <span className="inline-flex items-center gap-1 text-action"><Star className="size-3.5 fill-current" aria-hidden />Preferred</span>}
          {v.open_requests > 0 && <span>{plural(v.open_requests, "open request")}</span>}
          {!v.active && <Tag tone="over">Inactive</Tag>}
        </>}
        actions={<>{v.phone && <a href={`tel:${v.phone.replace(/[^\d+]/g, "")}`} className={buttonClass("secondary", "md", "lg:hidden")}><Phone className="size-4" aria-hidden />Call</a>}{canEdit && <>
          {!v.active && <Button loading={patch.isPending} onClick={() => patch.mutate({ active: true })}>Activate</Button>}
          <Button icon={<Pencil className="size-4" />} onClick={() => setOpen("edit")}>Edit</Button>
          <Menu trigger={<IconButton label="More actions" variant="secondary"><MoreHorizontal /></IconButton>}>
            <MenuItem icon={v.preferred ? <StarOff /> : <Star />} onSelect={() => patch.mutate({ preferred: !v.preferred })}>{v.preferred ? "Stop preferring" : "Prefer this vendor"}</MenuItem>
            {v.active && <MenuItem icon={<Power />} onSelect={() => patch.mutate({ active: false })}>Deactivate</MenuItem>}
            <MenuSeparator />
            <MenuItem icon={<Trash2 />} danger onSelect={() => setOpen("delete")}>Delete</MenuItem>
          </Menu>
        </>}</>} />
      {open === "edit" && <VendorForm vendor={v} onClose={() => setOpen(null)} />}
      <Confirm open={open === "delete"} onOpenChange={(o) => !o && setOpen(null)} title={`Delete ${v.company}?`} action="Delete vendor" pending={remove.isPending} onConfirm={() => remove.mutate()}>
        This cannot be undone. If there are requests, offers, shipments or invoices with them, we keep the record and only deactivate it.
      </Confirm>
    </>
  );
}

function Contact({ vendor: v }: { vendor: Vendor }) {
  const papers = [expiryWords("Licence", v.license_expires_on), expiryWords("Insurance", v.insurance_expires_on)].filter((p) => p != null);
  return (
    <Aside>
      <section>
        <h2>Contact</h2>
        <ul className="space-y-2 [&_svg]:mt-0.5 [&_svg]:size-4 [&_svg]:shrink-0 [&_svg]:text-muted">
          {v.contact_name && <li className="flex gap-2.5"><UserRound aria-hidden />{v.contact_name}</li>}
          {!numberIn(v.email) && <li className="flex gap-2.5"><Mail aria-hidden /><a href={`mailto:${v.email}`} className="min-w-0 break-all link">{v.email}</a></li>}
          {v.write_to === "whatsapp" && <li className="flex gap-2.5"><MessageCircle aria-hidden />Written to on WhatsApp</li>}
          {v.phone && <li className="flex gap-2.5"><Phone aria-hidden /><a href={`tel:${v.phone.replace(/[^\d+]/g, "")}`} className="num link">{v.phone}</a></li>}
          {v.address && <li className="flex gap-2.5"><MapPin aria-hidden /><span className="whitespace-pre-line">{v.address}</span></li>}
        </ul>
      </section>
      <section>
        <h2>Lanes</h2>
        {v.lanes.length ? <ul className="space-y-1">{v.lanes.map((l, i) => <li key={i}>{laneWords(l)}</li>)}</ul> : <p className="text-sm text-muted">None listed. Add them so this vendor is suggested for the right quotes.</p>}
      </section>
      <section>
        <h2>Licence and insurance</h2>
        {papers.length ? <ul className="space-y-2">{papers.map((p) => <li key={p.text}><Tag tone={p.tone}>{p.text}</Tag></li>)}</ul> : <p className="text-sm text-muted">No dates on file. Add them and we warn you 30 days before they run out.</p>}
        {v.license_number && <p className="mt-2 text-sm text-muted">Licence number <span className="font-ref text-ink">{v.license_number}</span></p>}
      </section>
      <section>
        <h2>Terms</h2>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 [&_dt]:text-muted">
          <dt>Payment</dt><dd>{v.payment_terms_days == null ? "Not set" : v.payment_terms_days === 0 ? "On receipt" : plural(v.payment_terms_days, "day")}</dd>
          <dt>Bills in</dt><dd>{v.currency}</dd>
          {v.rating && <><dt>Your rating</dt><dd>{v.rating} of 5</dd></>}
          <dt>Added</dt><dd>{fmtDate(v.created_at)}</dd>
        </dl>
      </section>
      <HubLink vendor={v} />
      <Notes key={v.id} vendor={v} />
    </Aside>
  );
}

function HubLink({ vendor: v }: { vendor: Vendor }) {
  const canEdit = useCan("contacts");
  const [asking, setAsking] = useState(false);
  const reset = useAction({
    run: () => call(client.POST("/api/v1/partners/{partner_id}/reset-link", at(v.id))),
    refresh: [keys.partners],
    success: "New link ready. The old one no longer works.",
    onDone: () => setAsking(false),
  });
  return (
    <section>
      <h2>Their link</h2>
      <p className="text-sm text-muted">One page where they see your open requests, their jobs and send invoices. No login needed, so share it only with them.</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <CopyButton text={v.portal_url}>Copy link</CopyButton>
        <a href={v.portal_url} target="_blank" rel="noreferrer" className="inline-flex h-7 items-center rounded px-2.5 text-sm font-medium hover:bg-ink/[0.07]">Open</a>
        {canEdit && <Button size="sm" variant="ghost" onClick={() => setAsking(true)}>Reset</Button>}
      </div>
      <Confirm open={asking} onOpenChange={setAsking} title="Make a new link?" action="Reset link" pending={reset.isPending} onConfirm={() => reset.mutate()}>
        The link {v.company} has now stops working straight away, including in emails you already sent. Do this if it reached the wrong person, then send them the new one.
      </Confirm>
    </section>
  );
}

function Notes({ vendor: v }: { vendor: Vendor }) {
  const canEdit = useCan("contacts");
  const saved = v.notes ?? "";
  const [text, setText] = useState(saved);
  const save = useAction({ run: () => call(client.PATCH("/api/v1/partners/{partner_id}", { ...at(v.id), body: { notes: text.trim() || null } })), refresh: [keys.partners], success: "Notes saved", onDone: (r) => setText(r.notes ?? "") });
  return (
    <section>
      <h2 id="vendor-notes">Notes</h2>
      {canEdit ? (
        <>
          <Textarea aria-labelledby="vendor-notes" rows={3} value={text} placeholder="Only your team sees this" onChange={(e) => setText(e.target.value)} />
          {text.trim() !== saved.trim() && <div className="mt-2 flex gap-2"><Button size="sm" variant="primary" loading={save.isPending} onClick={() => save.mutate()}>Save notes</Button><Button size="sm" variant="ghost" onClick={() => setText(saved)}>Undo changes</Button></div>}
        </>
      ) : <p className="whitespace-pre-line">{saved || <span className="text-sm text-muted">No notes.</span>}</p>}
    </section>
  );
}

const Loading = () => (
  <div role="status" aria-label="Loading">
    <div className="space-y-2 border-b border-line bg-panel px-4 pb-4 pt-5 md:px-6"><Skeleton className="h-6 w-64" /><Skeleton className="h-3.5 w-40" /></div>
    <PageBody className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]"><div className="sheet"><SkeletonRows rows={5} /></div><Skeleton className="h-80" /></PageBody>
  </div>
);
