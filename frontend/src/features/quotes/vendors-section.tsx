import { useState } from "react";
import { Link } from "react-router-dom";
import { BellRing, Plus, Send } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { fmtAgo, fmtDateTime, fmtMoney, plural } from "@/lib/format";
import { PARTNER_KIND, RATE_REQUEST } from "@/lib/labels";
import { Button, CopyButton, Deadline, Panel, Tag, Tooltip } from "@/ui";
import { AskVendors } from "./ask-vendors";
import { type Quote, useQuoteAction, useQuoteMailToast } from "./hooks";

type Request = S["RateRequestOut"];
const WAITING: Request["status"][] = ["queued", "sent", "viewed"];

function detail(r: Request): string {
  if (r.needs_approval) return "The email waits for your approval";
  switch (r.status) {
    case "queued": return "The mail is on its way";
    case "sent": return `Sent ${fmtAgo(r.sent_at)}, not opened yet`;
    case "viewed": return `Opened ${fmtAgo(r.viewed_at)}, no price yet`;
    case "answered": return `Answered ${fmtAgo(r.responded_at)}`;
    case "declined": return r.decline_reason ? `Can't quote: ${r.decline_reason}` : "Can't quote this one";
    case "closed": return "Closed without an answer";
  }
}

export function VendorsSection({ quote, editable }: { quote: Quote; editable: boolean }) {
  const requests = quote.rate_requests;
  const [asking, setAsking] = useState(false);
  const mailToast = useQuoteMailToast(quote.id);
  const remind = useQuoteAction<number>(quote.id, (request_id, path) => call(client.POST("/api/v1/quotes/{quote_id}/rate-requests/{request_id}/remind", { params: { path: { ...path, request_id } } })), { onDone: () => void mailToast("rate_reminder") });
  const picking = editable && (asking || !requests.length);
  const done = requests.filter((r) => !WAITING.includes(r.status)).length;

  return (
    <Panel flush title={<>Vendors {requests.length > 0 && <span className="num ml-1 font-sans text-sm font-normal text-muted">{done} of {requests.length} replied</span>}</>}
      actions={editable && requests.length > 0 && !asking && <Button size="sm" icon={<Plus className="size-4" />} onClick={() => setAsking(true)}>Ask more vendors</Button>}>
      {requests.length > 0 && (
        <ul className="divide-y divide-line">
          {requests.map((r) => {
            const offer = quote.offers.find((o) => o.partner.id === r.partner.id);
            const waiting = WAITING.includes(r.status);
            return (
              <li key={r.id} className="flex flex-wrap items-center gap-x-4 gap-y-1.5 px-4 py-2.5">
                <div className="min-w-0 flex-1">
                  <Link to={`/vendors/${r.partner.id}`} className="block truncate font-medium hover:text-action hover:underline">{r.partner.company}</Link>
                  <p className="truncate text-sm text-muted">{PARTNER_KIND[r.partner.kind]}{r.partner.contact_name ? `, ${r.partner.contact_name}` : ""}</p>
                </div>
                <div className="order-last min-w-0 basis-full sm:order-none sm:basis-60">
                  <p className="flex items-center gap-2">
                    {r.needs_approval ? <Tag tone="flag">Not sent yet</Tag> : <Tag tone={RATE_REQUEST[r.status].tone}>{RATE_REQUEST[r.status].label}</Tag>}
                    {offer ? <span className="num text-sm font-medium">{fmtMoney(offer.total, offer.currency)}</span> : waiting && <Deadline at={r.respond_by} />}
                  </p>
                  <Tooltip content={r.sent_at ? `Sent ${fmtDateTime(r.sent_at)}${r.respond_by ? `. Asked to answer by ${fmtDateTime(r.respond_by)}` : ""}` : undefined}>
                    <p className="mt-0.5 truncate text-sm text-muted">{detail(r)}{waiting && r.reminder_count > 0 ? `, reminded ${r.reminder_count === 1 ? "once" : `${r.reminder_count} times`}` : ""}</p>
                  </Tooltip>
                </div>
                <div className="flex items-center justify-end gap-1 sm:w-[136px]">
                  {editable && waiting && r.status !== "queued" && <Button size="sm" icon={<BellRing className="size-3.5" />} aria-label={`Remind ${r.partner.company}`} loading={remind.isPending && remind.variables === r.id} onClick={() => remind.mutate(r.id)}>Remind</Button>}
                  <CopyButton text={r.portal_url} label={`Copy the link ${r.partner.company} uses to answer`} />
                </div>
              </li>
            );
          })}
        </ul>
      )}
      {picking
        ? <div className={requests.length ? "border-t border-line" : undefined}><AskVendors quote={quote} onDone={() => setAsking(false)} onCancel={requests.length ? () => setAsking(false) : undefined} /></div>
        : !requests.length && <p className="flex items-center gap-2 p-4 text-sm text-muted"><Send className="size-4" aria-hidden />No vendors were asked for this one.</p>}
      {requests.length > 1 && picking && <p className="sr-only">{plural(requests.length, "vendor")} asked already</p>}
    </Panel>
  );
}
