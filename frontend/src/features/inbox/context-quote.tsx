import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { CheckCheck } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { keys, useAction, useCanEdit } from "@/api/hooks";
import { fmtDate, fmtNumber, plural } from "@/lib/format";
import { CARGO_FIELD, MODE, QUOTE_STAGE } from "@/lib/labels";
import { Button, buttonClass, Ref, Route, Tag, TRUST_TEXT, TrustBox, trustOf } from "@/ui";
import { Section, SectionSkeleton } from "./context-panel";

type Quote = S["QuoteOut"];

/** The route is already above the list; everything else AI read is shown for checking. */
const FIELDS = Object.keys(CARGO_FIELD).filter((f) => !["origin", "destination", "cargo_currency", "items"].includes(f));

/** Read as a sentence: "Still missing: weight, ready date". */
const MISSING: Record<string, string> = { origin: "where from", destination: "where to", ready_on: "ready date" };

function show(quote: Quote, field: string): string | null {
  const value = quote[field as keyof Quote];
  if (value == null || value === "" || value === false) return null;
  if (value === true) return "Yes";
  if (field === "mode") return MODE[value as keyof typeof MODE];
  if (field === "ready_on") return fmtDate(value as string);
  if (field === "cargo_value") return `${quote.cargo_currency ?? ""} ${fmtNumber(value as number, 2)}`.trim();
  return typeof value === "number" ? fmtNumber(value, 2) : String(value);
}

export function QuoteSection({ id, onEvidence }: { id: number; onEvidence: (text: string) => void }) {
  const canEdit = useCanEdit();
  const queryKey = [...keys.quotes, "detail", id];
  const { data: quote, isError } = useQuery({ queryKey, queryFn: () => call(client.GET("/api/v1/quotes/{quote_id}", { params: { path: { quote_id: id } } })) });
  const confirm = useAction({
    run: () => call(client.POST("/api/v1/quotes/{quote_id}/confirm", { params: { path: { quote_id: id } }, body: { fields: [] } })),
    refresh: [keys.quotes],
    success: "Marked as checked",
  });
  if (isError) return <Section title="Quote"><p className="text-sm text-muted">The quote did not load.</p></Section>;
  if (!quote) return <Section title="Quote"><SectionSkeleton /></Section>;

  const stage = QUOTE_STAGE[quote.stage];
  const ends = (["origin", "destination"] as const).filter((f) => quote[f] && trustOf(quote.field_meta[f]) !== "verified");
  const fields = [...ends, ...FIELDS].map((f) => ({ f, value: show(quote, f), meta: quote.field_meta[f] }))
    // The countries only repeat the route once somebody has checked them.
    .filter((x) => x.value && !(x.f.endsWith("_country") && trustOf(x.meta) === "verified"));
  const unchecked = fields.filter((x) => trustOf(x.meta) !== "verified").length;
  return (
    <Section title="Quote" aside={<span className="flex items-center gap-2"><Ref to={`/quotes/${quote.id}`}>{quote.ref}</Ref><Tag tone={stage.tone}>{stage.label}</Tag></span>}>
      <p className="mb-3 text-sm font-medium"><Route from={quote.origin} to={quote.destination} mode={quote.mode} /></p>
      {quote.missing.length > 0 && <p className="mb-3 rounded-sm bg-flag-soft px-2 py-1.5 text-sm text-flag-text">Still missing: {quote.missing.map((f) => MISSING[f] ?? (CARGO_FIELD[f] ?? f.replace(/_/g, " ")).replace(/ \(.*/, "").toLowerCase()).join(", ")}</p>}
      <dl className="space-y-1.5 text-sm">
        {fields.map(({ f, value, meta }) => {
          const trust = trustOf(meta);
          const evidence = meta?.evidence;
          return (
            <div key={f} className="flex items-center justify-between gap-3">
              <dt className="shrink-0 text-muted">{CARGO_FIELD[f]}</dt>
              <dd className="flex min-w-0 justify-end">
                <TrustBox trust={trust} className="num font-medium" onClick={evidence ? () => onEvidence(evidence) : undefined}
                  title={evidence ? `${trust === "verified" ? "" : `${TRUST_TEXT[trust]}. `}Show where it says "${evidence.length > 90 ? `${evidence.slice(0, 90)}...` : evidence}"` : undefined}>{value}</TrustBox>
              </dd>
            </div>
          );
        })}
        {quote.items.length > 0 && <div className="flex justify-between gap-3"><dt className="text-muted">Items</dt><dd className="font-medium">{plural(quote.items.length, "item")}</dd></div>}
      </dl>
      {quote.asked_count > 0 && <p className="mt-3 text-sm text-muted">{plural(quote.offer_count, "offer")} from {plural(quote.asked_count, "vendor")} asked</p>}
      <div className="mt-3.5 flex flex-wrap gap-2">
        <Link to={`/quotes/${quote.id}`} className={buttonClass("secondary", "sm", "h-8")}>Open quote</Link>
        {canEdit && unchecked > 0 && <Button size="sm" className="h-8" variant="ghost" loading={confirm.isPending} icon={<CheckCheck className="size-4" />} onClick={() => confirm.mutate()}>{unchecked === 1 ? "Mark checked" : `Mark all ${unchecked} checked`}</Button>}
      </div>
    </Section>
  );
}
