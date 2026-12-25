import { useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, Eye, Send, Ship, ThumbsDown, ThumbsUp, XCircle } from "lucide-react";
import { call, client } from "@/api/client";
import { cn } from "@/lib/cn";
import { fmtAgo, fmtDateTime, fmtMoney, plural } from "@/lib/format";
import { Button, buttonClass, Checkbox, Dialog, Field, Input, Panel } from "@/ui";
import { type Quote, useQuoteAction } from "./hooks";

const REASONS = ["Price too high", "Too slow to answer", "Transit time", "Went with another forwarder", "Shipment cancelled", "No reply"];

export function OutcomeSection({ quote, editable }: { quote: Quote; editable: boolean }) {
  const [deciding, setDeciding] = useState<"won" | "lost" | null>(null);
  const won = quote.stage === "won", lost = quote.stage === "lost";
  if (won || lost)
    return (
      <Panel title="Outcome">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          {won ? <CheckCircle2 className="size-8 shrink-0 text-clear" strokeWidth={1.5} aria-hidden /> : <XCircle className="size-8 shrink-0 text-muted" strokeWidth={1.5} aria-hidden />}
          <div className="min-w-0 flex-1 basis-60">
            <p className="font-head text-xl font-semibold leading-tight">{won ? `Won at ${fmtMoney(quote.sell_total, quote.sell_currency) || "no price"}` : "Lost"}</p>
            <p className="text-sm text-muted">{!won && (quote.lost_reason ? `${quote.lost_reason}. ` : "No reason was recorded. ")}{quote.decided_at && `Decided ${fmtDateTime(quote.decided_at)}.`} This quote is now read only.</p>
          </div>
          {won && quote.shipment_id && <Link to={`/shipments/${quote.shipment_id}`} className={buttonClass("primary")}><Ship className="size-4" aria-hidden />Open the shipment</Link>}
        </div>
      </Panel>
    );
  const steps = [
    { icon: Send, on: Boolean(quote.sent_at), text: quote.sent_at ? `Sent ${fmtAgo(quote.sent_at)}` : "Price not sent yet" },
    ...(quote.sent_at ? [{ icon: Eye, on: Boolean(quote.viewed_at), text: quote.viewed_at ? `Opened ${fmtAgo(quote.viewed_at)}` : "Not opened yet" }] : []),
  ];
  return (
    <Panel title="Customer's answer">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
        <div>
          <ul className="flex flex-wrap gap-x-5 gap-y-1">
            {steps.map(({ icon: Icon, on, text }) => <li key={text} className={cn("flex items-center gap-1.5 text-sm", on ? "font-medium" : "text-muted")}><Icon className="size-4" aria-hidden />{text}</li>)}
          </ul>
          <p className="mt-1 text-sm text-muted">{quote.sent_at ? "If they accept on their page this is filled in for you. If they answer by phone or mail, record it here." : "You can record the answer once there is a price, or close the request as lost."}</p>
        </div>
        {editable && (
          <div className="flex gap-2">
            <Button icon={<ThumbsUp className="size-4" />} disabled={quote.sell_total == null} onClick={() => setDeciding("won")}>Mark as won</Button>
            <Button icon={<ThumbsDown className="size-4" />} onClick={() => setDeciding("lost")}>Mark as lost</Button>
          </div>
        )}
      </div>
      {deciding && <DecideDialog quote={quote} outcome={deciding} onClose={() => setDeciding(null)} />}
    </Panel>
  );
}

function DecideDialog({ quote, outcome, onClose }: { quote: Quote; outcome: "won" | "lost"; onClose: () => void }) {
  const [reason, setReason] = useState("");
  const [notify, setNotify] = useState(true);
  const won = outcome === "won";
  const involved = quote.rate_requests.length;
  const chosen = quote.offers.find((o) => o.id === quote.selected_offer_id);
  const decide = useQuoteAction<void>(quote.id, (_, path) => call(client.POST("/api/v1/quotes/{quote_id}/outcome", { params: { path }, body: { outcome, reason: reason.trim() || null, notify_partners: notify && involved > 0 } })), {
    success: won ? "Won. The shipment is ready." : "Marked as lost", onDone: onClose,
  });
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()} title={won ? `${quote.ref} is won` : `${quote.ref} is lost`}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant={won ? "primary" : "danger"} loading={decide.isPending} onClick={() => decide.mutate()}>{won ? "Mark as won" : "Mark as lost"}</Button></>}>
      <div className="space-y-4">
        <p>{won ? <>This creates the shipment{chosen ? <> with <strong className="font-semibold">{chosen.partner.company}</strong></> : ""} and locks the quote. It cannot be undone.</> : "This closes the request and locks the quote. It cannot be undone."}</p>
        {!won && (
          <div>
            <p className="mb-1.5 text-sm font-medium" id="why-lost">Why?</p>
            <div className="mb-2 flex flex-wrap gap-1.5" role="group" aria-labelledby="why-lost">
              {REASONS.map((r) => <Button key={r} size="sm" aria-pressed={reason === r} className={reason === r ? "border-action bg-action-soft text-action" : undefined} onClick={() => setReason(reason === r ? "" : r)}>{r}</Button>)}
            </div>
            <Field label="In your own words" optional hint="Reasons add up in Reports, so you can see what costs you work."><Input value={reason} maxLength={255} onChange={(e) => setReason(e.target.value)} /></Field>
          </div>
        )}
        {involved > 0 && (
          <Checkbox checked={notify} onCheckedChange={(v) => setNotify(v === true)}
            label={<><span className="block">Tell the {plural(involved, "vendor")} we asked</span><span className="block text-sm text-muted">{won ? "The one you chose hears they have the job, the others that it went elsewhere." : "A short, polite note. Vendors who hear back answer faster next time."}</span></>} />
        )}
      </div>
    </Dialog>
  );
}
