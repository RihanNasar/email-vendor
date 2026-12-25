import { useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Bot } from "lucide-react";
import type { S } from "@/api/client";
import { useShipments } from "@/features/shipments/data";
import { VoyagePlan } from "@/features/shipments/voyage-plan";
import { fmtHours, plural } from "@/lib/format";
import { RouteMap, shipmentLane } from "@/map";
import { Button, buttonClass, Empty, History, Skeleton } from "@/ui";
import { SetupSteps, useSetup } from "./setup-steps";

const FEW = 6;

/** What a manager asks on the way in: where is everything, what is coming, what already happened. */
export function Briefing({ desk, me }: { desk: S["DeskOut"]; me: S["MeOut"] }) {
  const shipments = useShipments({ view: "active", limit: 100 });
  const rows = useMemo(() => shipments.data?.items ?? [], [shipments.data]);
  const lanes = useMemo(() => rows.map((r) => shipmentLane(r)), [rows]);
  const moving = rows.filter((r) => r.status === "in_transit").length;
  const held = rows.filter((r) => r.exception).length;
  const { steps, ready } = useSetup(me);
  const missing = steps.filter((s) => !s.done && !s.blocked && s.key !== "try");
  const quiet = !desk.quotes_open && !desk.shipments_active;

  if (quiet && ready && missing.length > 0)
    return <div className="mx-auto max-w-3xl px-6 py-10"><h2 className="mb-4 text-2xl">Nothing to do yet. Finish setting up</h2><SetupSteps steps={steps.filter((s) => s.key !== "try")} /></div>;

  return (
    <div className="scroll-thin h-full overflow-y-auto">
      <div className="bg-hull text-hull-ink">
        <RouteMap lanes={lanes} frame className="h-[clamp(240px,44vh,460px)]" inset={{ top: 40, left: 70, right: 80, bottom: 56 }} label={`Map of ${plural(rows.length, "active shipment")}. The list below has the same shipments.`} />
        <dl className="flex flex-wrap gap-x-10 gap-y-3 px-5 pb-5 pt-4 md:px-8">
          <Figure value={moving} label="on the way" />
          <Figure value={held} label="on hold" tone={held ? "text-over" : undefined} />
          <Figure value={desk.quotes_open} label={desk.quotes_open === 1 ? "open quote" : "open quotes"} />
          {desk.median_quote_hours_30d != null && <Figure value={fmtHours(desk.median_quote_hours_30d)} label="to quote, usually" />}
        </dl>
      </div>
      <div className="space-y-10 px-5 py-6 md:px-8 md:py-8">
        <section aria-labelledby="plan">
          <header className="flex flex-wrap items-baseline justify-between gap-x-4">
            <h2 id="plan" className="text-2xl">Where everything is</h2>
            <Link to="/shipments" className="font-semibold underline decoration-edge/60 underline-offset-[3px] hover:decoration-ink">All shipments</Link>
          </header>
          {shipments.isPending ? <Skeleton className="mt-4 h-72" />
            : rows.length ? <><VoyagePlan rows={rows.slice(0, 12)} /><p className="mt-2 text-sm text-muted">Positions are worked out from the dates, not tracked live.</p></>
            : <Empty title="Nothing is moving right now" action={<Link to="/quotes?new=1" className={buttonClass()}>New quote</Link>}>A shipment appears here when a quote is won.</Empty>}
        </section>
        <Handled events={desk.handled} />
      </div>
    </div>
  );
}

const Figure = ({ value, label, tone }: { value: ReactNode; label: string; tone?: string }) => (
  <div className="flex flex-col-reverse"><dt className="text-hull-muted">{label}</dt><dd className={`num font-head text-2xl ${tone ?? ""}`}>{value}</dd></div>
);

export function Handled({ events }: { events: S["EventOut"][] }) {
  const [all, setAll] = useState(false);
  return (
    <section aria-labelledby="handled">
      <h2 id="handled" className="flex items-center gap-2.5 border-b-2 border-ink pb-2 text-2xl"><Bot className="size-6 text-action" aria-hidden />Already done for you<span className="num font-sans text-base font-normal text-muted">{events.length} in 24 hours</span></h2>
      <div className="pt-4">
        {events.length ? <div className="gap-x-10 xl:columns-2 [&_li]:break-inside-avoid"><History events={all ? events : events.slice(0, FEW)} /></div> : (
          <p className="text-muted">Nothing in the last day. You decide what agents may do on their own in <Link to="/agents" className="font-medium text-ink underline">Agents</Link>.</p>
        )}
        {events.length > FEW && <Button className="mt-4" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${events.length}`}</Button>}
      </div>
    </section>
  );
}
