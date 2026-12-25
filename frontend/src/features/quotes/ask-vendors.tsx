import { useState } from "react";
import { Ban, Send } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { useCompany, usePartners } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { plural } from "@/lib/format";
import { PARTNER_KIND } from "@/lib/labels";
import { useDebounced } from "@/lib/use-debounced";
import { Button, Checkbox, Empty, ErrorState, Field, Input, SearchBox, SkeletonRows, Textarea } from "@/ui";
import { Link } from "react-router-dom";
import { type Quote, useQuoteAction, useQuoteMailToast, useSuggestions } from "./hooks";
import { fromLocalInput, toLocalInput } from "./time";

const SHOWN = 6;

/** Pick who to ask. Best matches first, with the reason; anyone who may not carry it is shown but cannot be picked. */
export function AskVendors({ quote, onDone, onCancel }: { quote: Quote; onDone: () => void; onCancel?: () => void }) {
  const suggestions = useSuggestions(quote.id, true);
  const company = useCompany();
  const [picked, setPicked] = useState<Map<number, string>>(new Map());
  const [all, setAll] = useState(false);
  const [q, setQ] = useState("");
  const search = useDebounced(q.trim());
  const [by, setBy] = useState(() => toLocalInput(new Date(new Date().getTime() + (company?.rate_request_hours ?? 24) * 3600_000).toISOString()));
  const [note, setNote] = useState("");
  const mailToast = useQuoteMailToast(quote.id);
  const ask = useQuoteAction<void>(quote.id, (_, path) => call(client.POST("/api/v1/quotes/{quote_id}/request-rates", { params: { path }, body: { partner_ids: [...picked.keys()], respond_by: fromLocalInput(by), note: note.trim() || null } })), {
    onDone: () => { void mailToast("rate_request"); onDone(); },
  });

  const found = usePartners({ q: search, active: true, limit: 50 });
  const known = new Map((suggestions.data ?? []).map((s) => [s.partner.id, s]));
  const asked = new Set(quote.rate_requests.map((r) => r.partner.id));
  const rows: S["PartnerSuggestion"][] = search
    ? (found.data?.items ?? []).map((p) => known.get(p.id) ?? { partner: p, reasons: [], already_asked: asked.has(p.id), blocked_reason: p.compliance === "expired" ? "A licence or insurance has expired" : null })
    : (suggestions.data ?? []).filter((s) => !s.already_asked);
  const shown = search || all ? rows : rows.slice(0, SHOWN);
  const best = (suggestions.data ?? []).filter((s) => !s.already_asked && !s.blocked_reason).slice(0, 3);
  const toggle = (s: S["PartnerSuggestion"]) => setPicked((prev) => {
    const next = new Map(prev);
    if (!next.delete(s.partner.id)) next.set(s.partner.id, s.partner.company);
    return next;
  });
  const noRoute = quote.kind !== "supply" && quote.missing.some((m) => m === "origin" || m === "destination");
  const past = by !== "" && new Date(by) < new Date();

  if (suggestions.isPending) return <SkeletonRows rows={4} />;
  if (suggestions.isError) return <ErrorState error={suggestions.error} retry={() => void suggestions.refetch()} />;
  if (!suggestions.data.length && !search)
    return <Empty title="No vendors to ask yet" className="py-8" action={<Link to="/vendors" className="font-medium text-action underline underline-offset-2">Add your vendors</Link>}>Add the carriers, truckers and brokers you work with, and the best fits for each request show up here.</Empty>;

  return (
    <div>
      <div className="flex flex-wrap items-center gap-2 px-4 pb-2 pt-3">
        <SearchBox value={q} onChange={setQ} placeholder="Find any vendor" className="w-full sm:w-64" />
        {!search && best.length > 1 && picked.size === 0 && <Button size="sm" variant="ghost" onClick={() => setPicked(new Map(best.map((s) => [s.partner.id, s.partner.company])))}>Pick the best {best.length}</Button>}
      </div>
      {shown.length === 0 ? <p className="px-4 pb-4 pt-2 text-sm text-muted">{search ? (found.isFetching ? "Searching" : `No vendor matches "${search}"`) : "Every vendor has been asked."}</p> : (
        <ul className="divide-y divide-line border-t border-line">
          {shown.map((s) => {
            const stopped = Boolean(s.blocked_reason) || s.already_asked;
            const on = picked.has(s.partner.id);
            return (
              <li key={s.partner.id} className={cn("relative flex min-h-[52px] items-center gap-3 px-4 py-2", on && "bg-action-soft", !stopped && "hover:bg-sunken", on && "hover:bg-action-soft")}>
                {s.blocked_reason ? <Ban className="size-[18px] shrink-0 text-over" aria-label="Cannot be asked" /> : <Checkbox checked={on || s.already_asked} disabled={stopped} onCheckedChange={() => toggle(s)} aria-label={`Ask ${s.partner.company}`} className="after:absolute after:inset-0" />}
                <span className="min-w-0 flex-1">
                  <span className={cn("block truncate font-medium", stopped && "text-muted")}>{s.partner.company} <span className="font-normal text-muted">{PARTNER_KIND[s.partner.kind]}</span></span>
                  <span className={cn("block text-sm", s.blocked_reason ? "text-over" : "text-muted")}>{s.blocked_reason ?? (s.already_asked ? "Already asked" : s.reasons.join(". ") || "No history yet")}</span>
                </span>
                {s.blocked_reason && <Link to={`/vendors/${s.partner.id}`} className="relative shrink-0 text-sm text-action underline underline-offset-2">Update</Link>}
              </li>
            );
          })}
        </ul>
      )}
      {!search && rows.length > SHOWN && <button type="button" onClick={() => setAll(!all)} className="h-10 w-full border-t border-line text-sm font-medium text-action hover:bg-sunken">{all ? "Show fewer" : `Show ${rows.length - SHOWN} more`}</button>}

      <div className="grid gap-x-4 gap-y-3 border-t border-line p-4 sm:grid-cols-[220px_minmax(0,1fr)]">
        <Field label="Answer by" error={past ? "This is in the past" : undefined}><Input type="datetime-local" value={by} onChange={(e) => setBy(e.target.value)} /></Field>
        <Field label="Note to vendors" optional hint="We take out the customer's name before vendors see it."><Textarea rows={2} value={note} placeholder="Anything they should know, e.g. direct service preferred" onChange={(e) => setNote(e.target.value)} /></Field>
        <div className="flex flex-wrap items-center gap-2 sm:col-span-2">
          <Button variant={picked.size ? "primary" : "secondary"} icon={<Send className="size-4" />} disabled={!picked.size || noRoute || past} loading={ask.isPending} onClick={() => ask.mutate()}>
            {picked.size ? `Ask ${plural(picked.size, "vendor")} for a rate` : "Ask for rates"}
          </Button>
          {onCancel && <Button variant="ghost" onClick={onCancel}>Cancel</Button>}
          <p className="text-sm text-muted">{noRoute ? "Fill in where it goes from and to first." : picked.size ? "Each gets their own email. They never see each other." : "Pick at least one vendor."}</p>
        </div>
      </div>
    </div>
  );
}
