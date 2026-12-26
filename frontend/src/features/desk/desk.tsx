import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { keys, useMayDecide, useMe } from "@/api/hooks";
import { TABS, useOutboxTab } from "@/features/approvals/use-outbox";
import { plural } from "@/lib/format";
import { useShortcuts } from "@/lib/shortcuts";
import { Button, ErrorState, Skeleton, SkeletonRows } from "@/ui";
import { JobPane } from "./job-pane";
import { buildQueue, headline, nextAfter, parseKey } from "./queue";
import { QueueList } from "./queue-list";
import { SetupSteps, useSetup } from "./setup-steps";

export function Desk() {
  const me = useMe();
  const desk = useQuery({ queryKey: keys.desk, queryFn: () => call(client.GET("/api/v1/desk")), refetchInterval: 60_000 });
  if (me.isPending || (desk.isPending && me.data?.has_data !== false)) return <LoadingDesk />;
  if (me.isError) return <ErrorState error={me.error} retry={() => void me.refetch()} />;
  if (!me.data.has_data) return <FirstRun me={me.data} />;
  if (desk.isError && !desk.data) return <ErrorState error={desk.error} retry={() => void desk.refetch()} />;
  return desk.data ? <Working desk={desk.data} me={me.data} /> : null;
}

/** A short list, then one thing at a time. Finish it and the next opens, so a morning is one pass from top to bottom. */
function Working({ desk, me }: { desk: S["DeskOut"]; me: S["MeOut"] }) {
  const [params, setParams] = useSearchParams();
  const outbox = useOutboxTab(TABS[0]);
  const mayDecide = useMayDecide();
  const drafts = outbox.items.filter(mayDecide);
  const sections = buildQueue(desk.items, drafts);
  const jobs = sections.flatMap((s) => s.jobs);
  const order = jobs.map((j) => j.key);
  const late = jobs.filter((j) => j.severity === "over").length;

  const at = params.get("do");
  const target = useMemo(() => parseKey(at), [at]);
  const place = at ? order.indexOf(at) : -1;
  // The order as it was while this one was still in it, so the next one is the one that stood below it.
  const [known, setKnown] = useState<string[]>([]);
  if (place >= 0 && known.join() !== order.join()) setKnown(order);
  const nextKey = at ? nextAfter(place >= 0 ? order : known, at, order.filter((k) => k !== at)) : null;
  const next = jobs.find((j) => j.key === nextKey) ?? null;

  const open = (key: string | null) => setParams((now) => { const p = new URLSearchParams(now); if (key) p.set("do", key); else p.delete("do"); return p; });
  const step = (by: 1 | -1) => {
    if (!at) { if (by > 0 && order[0]) open(order[0]); return; }
    const to = by > 0 ? nextKey : order[place - 1];
    if (to) open(to);
  };
  useShortcuts({ j: () => step(1), k: () => step(-1), Escape: at ? () => open(null) : undefined, Enter: undefined });

  if (target)
    return <JobPane at={target} done={place < 0 && !outbox.isPending} drafts={drafts} place={place} total={jobs.length} next={next} onNext={() => open(nextKey)} onStep={step} onClose={() => open(null)} onOpen={open} />;
  return (
    <div className="mx-auto w-full max-w-[760px] px-5 pb-20 pt-8 md:pb-28 md:pt-20">
      <header className="flex flex-wrap items-end justify-between gap-x-8 gap-y-6 pb-8 md:pb-14">
        <div>
          <p className="text-muted">{new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })}</p>
          <h1 className="mt-2 text-3xl md:text-4xl">{headline(late, jobs.length - late)}</h1>
        </div>
        {jobs.length > 0 && <Button variant="primary" size="lg" className="md:mb-1.5" onClick={() => open(order[0])}>Start<ArrowRight className="size-4" aria-hidden /></Button>}
      </header>
      {jobs.length ? <QueueList sections={sections} onOpen={open} /> : outbox.isPending ? <SkeletonRows rows={3} /> : <Quiet desk={desk} me={me} />}
      <Pulse desk={desk} me={me} />
    </div>
  );
}

function Quiet({ desk, me }: { desk: S["DeskOut"]; me: S["MeOut"] }) {
  const { steps, ready } = useSetup(me);
  const missing = steps.filter((s) => !s.done && !s.blocked && s.key !== "try");
  if (ready && missing.length > 0 && !desk.quotes_open && !desk.shipments_active)
    return <section><h2 className="mb-4 text-xl">Finish setting up</h2><SetupSteps steps={steps.filter((s) => s.key !== "try")} /></section>;
  return <p className="text-lg text-muted">Nothing is late and nothing waits for you. New work shows up here by itself.</p>;
}

/** What a manager asks on the way in, in one breath. The pages behind the words have the rest. */
function Pulse({ desk, me }: { desk: S["DeskOut"]; me: S["MeOut"] }) {
  const handled = desk.handled.length;
  return (
    <footer className="mt-14 space-y-1 text-muted">
      {(desk.shipments_active > 0 || desk.quotes_open > 0) && (
        <p><Link to="/shipments?layout=map" className="link hover:text-ink">{plural(desk.shipments_active, "active shipment")}</Link> and <Link to="/quotes" className="link hover:text-ink">{plural(desk.quotes_open, "open quote")}</Link>.</p>
      )}
      {handled > 0 && <p>Agents did <Link to="/agents" className="link hover:text-ink">{plural(handled, "thing")} for you</Link> since yesterday.</p>}
      {!me.mailbox_connected && me.permissions.includes("manage") && <p className="lg:hidden">No mailbox is connected, so mail is not coming in or going out. <Link to="/settings/mailbox" className="link text-ink">Connect one</Link></p>}
    </footer>
  );
}

function FirstRun({ me }: { me: S["MeOut"] }) {
  const { steps, ready } = useSetup(me);
  const done = steps.filter((s) => s.done).length;
  return (
    <>
      <header className="px-5 pb-6 pt-10 md:pt-20">
        <div className="mx-auto w-full max-w-3xl">
          <h1 className="text-3xl md:text-4xl">Welcome, {me.user.name.split(" ")[0]}. Four things to set up</h1>
          <p className="mt-3 max-w-xl text-lg text-muted">After that, this page lists what needs you each morning: late replies, quotes to send, shipments going off plan, bills that are too high.</p>
        </div>
      </header>
      <div className="mx-auto w-full max-w-3xl px-5 pb-20">
        <p className="num mb-2 font-medium" role="status">{ready ? `${done} of ${steps.length} done, in any order` : " "}</p>
        <SetupSteps steps={steps} />
      </div>
    </>
  );
}

const LoadingDesk = () => (
  <div role="status" aria-label="Loading your day" className="mx-auto w-full max-w-[760px] px-5 pt-8 md:pt-20">
    <Skeleton className="h-4 w-40" /><Skeleton className="mb-14 mt-4 h-12 w-80 max-w-full" /><SkeletonRows rows={5} />
  </div>
);
