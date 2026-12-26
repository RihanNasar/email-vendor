import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { call, client, type S } from "@/api/client";
import { keys, useAction, useCan } from "@/api/hooks";
import { IntervalPick, PlanCard, type Interval } from "@/features/website/plans";
import { fmtDate, plural } from "@/lib/format";
import { Button, Confirm, ErrorState, Skeleton } from "@/ui";
import { Locked, OWNER_ONLY, Section } from "./parts";

type Billing = S["BillingOut"];

function standing(b: Billing): string {
  if (b.key === "managed") return "Your plan is arranged with us directly.";
  if (b.key === "trial") return b.ended ? "Your trial has ended. Choose a plan and everything carries on where you left it." : `Everything is included until ${fmtDate(b.trial_ends_at)}. After that you choose a plan, or you can only look.`;
  if (b.ended) return "Your subscription has ended. Choose a plan to carry on.";
  if (b.payment_failed) return "The last payment failed. Check your card, so nothing stops.";
  if (b.cancelled) return `Cancelled. It runs until ${fmtDate(b.paid_until)}.`;
  return `${b.status === "trialing" ? "First payment" : "Renews"} on ${fmtDate(b.paid_until)}, by the ${b.interval}.`;
}

export function BillingSettings() {
  const query = useQuery({ queryKey: keys.billing, queryFn: () => call(client.GET("/api/v1/billing")) });
  if (query.isError) return <ErrorState error={query.error} retry={() => void query.refetch()} />;
  if (!query.data) return <Section title="Plan"><Skeleton className="h-28" /><Skeleton className="mt-6 h-80" /></Section>;
  return <Loaded billing={query.data} />;
}

function Loaded({ billing: b }: { billing: Billing }) {
  const canEdit = useCan("manage");
  const [params, setParams] = useSearchParams();
  const [interval, setInterval] = useState<Interval>(b.interval ?? (localStorage.getItem("fp-pay-by") === "year" ? "year" : "month"));
  const [picked, setPicked] = useState<S["PlanOut"] | null>(null);
  const [stopping, setStopping] = useState(false);
  const refresh = [keys.billing, keys.me];
  const choose = useAction({
    run: (plan: S["PlanOut"]) => call(client.POST("/api/v1/billing/plan", { body: { plan: plan.key, interval } })), refresh,
    success: (r) => (r.url ? undefined : `You are on ${r.billing.name} now`),
    onDone: (r) => { setPicked(null); if (r.url) window.location.assign(r.url); },
  });
  const stop = useAction({ run: (cancel: boolean) => call(client.POST("/api/v1/billing/cancel", { body: { cancel } })), refresh, success: (r) => (r.cancelled ? `Cancelled. It runs until ${fmtDate(r.paid_until)}` : "Your plan carries on"), onDone: () => setStopping(false) });
  const portal = useAction({ run: () => call(client.POST("/api/v1/billing/portal")), onDone: (r) => window.location.assign(r.url) });
  const check = useAction({ run: () => call(client.POST("/api/v1/billing/refresh")), refresh, success: (r) => (r.key === "trial" ? "Your payment is being confirmed. Look again in a minute." : `Thank you. You are on ${r.name}.`) });

  // Back from the payment page: ask how it went, once.
  const back = params.has("paid") && canEdit;
  const asked = useRef(false);
  const { mutate } = check;
  useEffect(() => { if (!back || asked.current) return; asked.current = true; setParams({}, { replace: true }); mutate(); }, [back, mutate, setParams]);

  const paying = (b.key === "starter" || b.key === "team") && !b.ended;
  return (
    <Section title="Plan">
      {!canEdit && <Locked>{OWNER_ONLY}</Locked>}
      <div className="relief px-6 py-6 md:px-8">
        <h3 className="text-xl">{b.name}</h3>
        <p className="mt-1.5 max-w-prose text-muted">{standing(b)}</p>
        <p className="mt-3">{plural(b.people, "person", "people")}{b.people_limit != null && ` of ${b.people_limit}`} <span className="text-muted">who can change things</span></p>
        {canEdit && (b.has_invoices || paying) && (
          <div className="mt-5 flex flex-wrap gap-2">
            {b.has_invoices && b.card_payment && <Button loading={portal.isPending} onClick={() => portal.mutate()}>Card and invoices</Button>}
            {paying && (b.cancelled ? <Button loading={stop.isPending} onClick={() => stop.mutate(false)}>Keep my plan</Button> : <Button variant="ghost" onClick={() => setStopping(true)}>Cancel</Button>)}
          </div>
        )}
      </div>
      {b.key !== "managed" && (
        <>
          <div className="mb-5 mt-10 flex flex-wrap items-center justify-between gap-3"><h3 className="text-xl">{paying ? "Change your plan" : "Choose a plan"}</h3><IntervalPick value={interval} onChange={setInterval} /></div>
          <div className="grid gap-4 md:grid-cols-2">
            {b.plans.map((p) => {
              const here = paying && p.key === b.key && interval === b.interval;
              return (
                <PlanCard key={p.key} plan={p} interval={interval} currency={b.currency} lifted={here}>
                  <Button className="w-full" size="lg" variant={here || paying ? "secondary" : "primary"} disabled={!canEdit || here || !b.card_payment} loading={choose.isPending && choose.variables?.key === p.key} onClick={() => (paying ? setPicked(p) : choose.mutate(p))}>{here ? "Your plan" : paying ? `Change to ${p.name}` : `Choose ${p.name}`}</Button>
                </PlanCard>
              );
            })}
          </div>
          <p className="mt-5 text-sm text-muted">{b.card_payment ? "You pay on Stripe's page. We never see your card. Prices without tax." : <>Card payment is not set up here yet.{b.contact_email && <> Write to <a className="link text-ink" href={`mailto:${b.contact_email}`}>{b.contact_email}</a>.</>}</>}</p>
        </>
      )}
      {b.key === "managed" && b.contact_email && <p className="mt-5 text-muted">Questions about it? Write to <a className="link text-ink" href={`mailto:${b.contact_email}`}>{b.contact_email}</a>.</p>}
      <Confirm open={picked != null} onOpenChange={(o) => !o && setPicked(null)} danger={false} title={`Change to ${picked?.name}, by the ${interval}?`} action="Change plan" pending={choose.isPending} onConfirm={() => picked && choose.mutate(picked)}>
        It changes straight away. What is left of the current period counts towards it, and the difference is on your next invoice.
      </Confirm>
      <Confirm open={stopping} onOpenChange={setStopping} title="Cancel your plan?" action="Cancel plan" pending={stop.isPending} onConfirm={() => stop.mutate(true)}>
        It runs until {fmtDate(b.paid_until)}. After that you can still look things up, but nothing changes and no mail is read or sent. You can come back any time.
      </Confirm>
    </Section>
  );
}
