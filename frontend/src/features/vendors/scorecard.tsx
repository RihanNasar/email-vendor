import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { fmtHours, fmtPct, plural } from "@/lib/format";
import { Tooltip } from "@/ui";
import { priceWords, scoreWords } from "./words";

type Card = S["Scorecard"];

/** The score in a solid box, like a check digit: it was worked out from records, not guessed. */
export function ScoreBox({ card, large }: { card: Card; large?: boolean }) {
  if (card.score == null) return <Tooltip content={scoreWords(card)}><span className="text-sm leading-tight text-muted">Not enough history</span></Tooltip>;
  return (
    <Tooltip content={scoreWords(card)}>
      <span className={cn("num inline-grid shrink-0 place-items-center self-start rounded-[2px] border-ink/70 font-head font-semibold leading-none", large ? "h-14 min-w-14 border-[3px] px-2 text-3xl" : "h-7 min-w-8 border-2 px-1 text-lg")}>
        <span className="sr-only">Score </span>{card.score}
      </span>
    </Tooltip>
  );
}

const judge = (score: number) => (score >= 85 ? "One of your most dependable vendors" : score >= 70 ? "Dependable" : score >= 50 ? "Mixed. Check the weak points below" : "Often lets you down");

/** Each measure as an answer, with what it was measured on. */
export function Scorecard({ card }: { card: Card }) {
  const rows: { ask: string; answer: string | null; basis: string }[] = [
    { ask: "Do they answer?", answer: card.response_rate_pct == null ? null : `${fmtPct(card.response_rate_pct)} of the time`, basis: card.requests ? `Answered ${card.answered} of ${plural(card.requests, "request")}` : "No rate requests sent yet" },
    { ask: "How fast?", answer: card.median_response_hours == null ? null : `${fmtHours(card.median_response_hours)}, typically`, basis: card.median_response_hours == null ? "No timed answers yet" : "Half of their answers were quicker, half slower" },
    { ask: "Are they cheap?", answer: priceWords(card.price_index), basis: card.offers ? `On average, over ${plural(card.offers, "offer")}` : "No offers yet" },
    { ask: "Do they win work?", answer: card.win_rate_pct == null ? null : `${card.wins} of ${plural(card.offers, "offer")}`, basis: card.win_rate_pct == null ? "No offers yet" : `${fmtPct(card.win_rate_pct)} of what they offered became a job` },
    { ask: "Do they deliver on time?", answer: card.on_time_pct == null ? null : `${fmtPct(card.on_time_pct)} of the time`, basis: card.shipments ? `${plural(card.shipments, "shipment")} with them` : "No shipments with them yet" },
    { ask: "Are their bills right?", answer: card.invoice_accuracy_pct == null ? null : `${fmtPct(card.invoice_accuracy_pct)} of the time`, basis: card.invoices ? `${plural(card.invoices, "invoice")} received` : "No invoices yet" },
  ];
  return (
    <div>
      <div className="flex items-center gap-4 border-b border-line p-4">
        {card.score != null && <ScoreBox card={card} large />}
        <div>
          <p className="font-head text-xl font-semibold">{card.score == null ? "Not enough history for a score" : judge(card.score)}</p>
          <p className="text-sm text-muted">{card.score == null
            ? `It appears after 3 answered requests or 3 delivered shipments. So far ${plural(card.answered, "answer")} and ${plural(card.shipments, "shipment")}.`
            : "Out of 100. On-time delivery counts most, then answering, right bills and price."}</p>
        </div>
      </div>
      <dl className="grid sm:grid-cols-2">
        {rows.map((r) => (
          <div key={r.ask} className="border-b border-line px-4 py-3 last:border-b-0 sm:odd:border-r sm:[&:nth-last-child(2)]:border-b-0">
            <dt className="text-sm text-muted">{r.ask}</dt>
            <dd><span className={cn("block font-medium", r.answer ? "text-md" : "text-muted")}>{r.answer ?? "Not known yet"}</span><span className="block text-sm text-muted">{r.basis}</span></dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
