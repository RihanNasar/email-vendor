import { useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Bot, Check, ChevronDown } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { keys, useMe } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { fmtHours, plural } from "@/lib/format";
import { Button, buttonClass, ErrorState, History, PageBody, PageHeader, Segmented, Skeleton, SkeletonRows } from "@/ui";
import { SetupSteps, useSetup } from "./setup-steps";
import { SECTIONS, WorkList } from "./work-list";

export function Desk() {
  const me = useMe();
  const desk = useQuery({ queryKey: keys.desk, queryFn: () => call(client.GET("/api/v1/desk")), refetchInterval: 60_000 });
  if (me.isPending || (desk.isPending && me.data?.has_data !== false)) return <LoadingDesk />;
  if (me.isError) return <ErrorState error={me.error} retry={() => void me.refetch()} />;
  if (!me.data.has_data) return <FirstRun me={me.data} />;
  if (desk.isError) return <ErrorState error={desk.error} retry={() => void desk.refetch()} />;
  return desk.data ? <Working desk={desk.data} me={me.data} /> : null;
}

function headline(items: S["DeskItem"][]): string {
  const late = items.filter((i) => i.severity === "over").length;
  const rest = items.length - late;
  if (!items.length) return "All clear";
  if (!late) return `Nothing is late. ${plural(rest, "thing")} to do`;
  return `${plural(late, "thing")} ${late === 1 ? "is" : "are"} late${rest ? `, ${rest} more to do` : ""}`;
}

function Working({ desk, me }: { desk: S["DeskOut"]; me: S["MeOut"] }) {
  const [params, setParams] = useSearchParams();
  const show = SECTIONS.find((s) => s.key === params.get("show"))?.key;
  const count = (key: string) => desk.items.filter((i) => i.group === key).length;
  const items = show ? desk.items.filter((i) => i.group === show) : desk.items;
  const setShow = (value: string) => setParams((now) => { const next = new URLSearchParams(now); if (value === "everything") next.delete("show"); else next.set("show", value); return next; }, { replace: true });
  const today = new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });

  return (
    <>
      <PageHeader title={headline(desk.items)}
        meta={
          <>
            <span>{today}</span>
            <Fact to="/quotes" value={desk.quotes_open}>open {desk.quotes_open === 1 ? "quote" : "quotes"}</Fact>
            <Fact to="/shipments" value={desk.shipments_active}>active {desk.shipments_active === 1 ? "shipment" : "shipments"}</Fact>
            {desk.median_quote_hours_30d != null && <span>Typical time to quote <span className="num font-medium text-ink">{fmtHours(desk.median_quote_hours_30d)}</span></span>}
          </>
        }
        actions={desk.pending_approvals > 0 && !desk.items.some((i) => i.href.startsWith("/approvals")) && (
          <Link to="/approvals" className={buttonClass("flag", "md", "max-md:h-11")}>{plural(desk.pending_approvals, "draft")} to approve</Link>
        )}>
        {desk.items.length > 0 && (
          <Segmented label="Show" size="md" value={show ?? "everything"} onChange={setShow}
            options={[{ value: "everything", label: "Everything", count: desk.items.length }, ...SECTIONS.filter((s) => count(s.key) || s.key === show).map((s) => ({ value: s.key as string, label: s.short, count: count(s.key) }))]} />
        )}
      </PageHeader>
      <PageBody>
        <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_320px] xl:gap-8">
          {!desk.items.length ? <AllClear desk={desk} me={me} />
            : items.length ? <WorkList items={items} />
            : <Clear title="Nothing left here"><Button onClick={() => setShow("everything")}>Show everything</Button></Clear>}
          <Handled events={desk.handled} />
        </div>
      </PageBody>
    </>
  );
}

const Fact = ({ to, value, children }: { to: string; value: number; children: ReactNode }) => (
  <Link to={to} className="hover:text-ink hover:underline"><span className="num font-medium text-ink">{value}</span> {children}</Link>
);

function Clear({ title, text, children }: { title: string; text?: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center rounded border border-line bg-panel px-6 py-16 text-center">
      <span aria-hidden className="grid size-16 place-items-center rounded border-[3px] border-clear text-clear"><Check className="size-9" strokeWidth={3} /></span>
      <p className="mt-5 font-head text-3xl font-semibold">{title}</p>
      {text && <p className="mt-1.5 max-w-sm text-muted">{text}</p>}
      <div className="mt-6 flex flex-wrap justify-center gap-2">{children}</div>
    </div>
  );
}

/** A quiet workspace that is still missing something gets the missing steps, not congratulations. */
function AllClear({ desk, me }: { desk: S["DeskOut"]; me: S["MeOut"] }) {
  const { steps, ready } = useSetup(me);
  const quiet = !desk.quotes_open && !desk.shipments_active;
  const left = steps.filter((s) => !s.done && !s.blocked && s.key !== "try");
  if (quiet && ready && left.length > 0)
    return <section><h2 className="mb-2 px-1 text-xl">Nothing to do yet. Finish setting up</h2><SetupSteps steps={steps.filter((s) => s.key !== "try")} /></section>;
  return (
    <Clear title="All clear" text={desk.shipments_active ? `Nothing is late and nothing waits for you. ${plural(desk.shipments_active, "shipment")} on plan.` : "Nothing is late and nothing waits for you."}>
      <Link to="/quotes?new=1" className={buttonClass("secondary")}>New quote</Link>
      <Link to="/shipments" className={buttonClass("ghost")}>See shipments</Link>
    </Clear>
  );
}

const FEW = 5;

function Handled({ events }: { events: S["EventOut"][] }) {
  const [open, setOpen] = useState(() => window.matchMedia("(min-width: 1280px)").matches);
  const [all, setAll] = useState(false);
  return (
    <section aria-labelledby="handled" className="xl:sticky xl:top-6">
      <h2 id="handled">
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex min-h-11 w-full items-center gap-2 rounded px-1 text-left text-xl hover:bg-ink/[0.04]">
          <Bot className="size-5 text-action" aria-hidden />
          <span className="flex-1">Handled for you <span className="num font-sans text-sm font-normal text-muted">{events.length} in 24 hours</span></span>
          <ChevronDown className={cn("size-4 text-muted transition-transform", open && "rotate-180")} aria-hidden />
        </button>
      </h2>
      {open && (
        <div className="mt-1.5 border-t border-line px-1 pt-3">
          {events.length ? <History events={all ? events : events.slice(0, FEW)} /> : (
            <p className="text-sm text-muted">Nothing in the last day. You decide what agents may do on their own in <Link to="/agents" className="text-action hover:underline">Agents</Link>.</p>
          )}
          {events.length > FEW && <Button size="sm" variant="ghost" className="-ml-2.5 mt-3" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${events.length}`}</Button>}
        </div>
      )}
    </section>
  );
}

function FirstRun({ me }: { me: S["MeOut"] }) {
  const { steps, ready } = useSetup(me);
  const done = steps.filter((s) => s.done).length;
  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-8 md:py-14">
      <h1 className="text-3xl">Set up your desk, {me.user.name.split(" ")[0]}</h1>
      <p className="mt-2 max-w-xl text-md text-muted">
        This page will list what needs you each morning: late replies, quotes to send, shipments going off plan, bills that are too high. Four things get it going, in any order.
      </p>
      <p className="num mb-2 mt-7 text-sm font-medium" role="status">{ready ? `${done} of ${steps.length} done` : " "}</p>
      <SetupSteps steps={steps} />
    </div>
  );
}

const LoadingDesk = () => (
  <div role="status" aria-label="Loading your desk">
    <div className="space-y-3 border-b border-line bg-panel px-4 py-4 md:px-6"><Skeleton className="h-7 w-72 max-w-full" /><Skeleton className="h-4 w-80 max-w-full" /><Skeleton className="h-9 w-96 max-w-full" /></div>
    <PageBody><SkeletonRows rows={7} className="max-w-[1040px] rounded border border-line bg-panel" /></PageBody>
  </div>
);
