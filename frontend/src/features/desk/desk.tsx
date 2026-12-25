import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Check } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { keys, useMayDecide, useMe } from "@/api/hooks";
import { TABS, useOutboxTab } from "@/features/approvals/use-outbox";
import { cn } from "@/lib/cn";
import { useShortcuts } from "@/lib/shortcuts";
import { Button, ErrorState, SkeletonRows } from "@/ui";
import { Briefing } from "./briefing";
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

/** The list on the left, the work on the right. Finish one and the next opens, so a morning is one pass from top to bottom. */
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

  return (
    <div className="flex h-full overflow-hidden">
      <section aria-label="To do" className={cn("min-w-0 flex-1 flex-col border-line lg:flex lg:w-[348px] lg:flex-none lg:border-r xl:w-[400px]", target ? "hidden" : "flex")}>
        <div className="scroll-thin min-h-0 flex-1 overflow-y-auto">
          <header className="bg-hull px-5 pb-5 pt-6 text-hull-ink lg:px-6">
            <p className="text-hull-muted">{new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })}</p>
            <h1 className="mt-1 text-[30px] leading-[34px]">{headline(late, jobs.length - late)}</h1>
            {jobs.length > 0 && !at && <Button variant="primary" size="lg" className="mt-4" onClick={() => open(order[0])}>Start at the top<ArrowRight className="size-4" aria-hidden /></Button>}
            {at && <button type="button" onClick={() => open(null)} className="mt-3 rounded-sm font-semibold underline decoration-hull-ink/40 underline-offset-[3px] hover:decoration-hull-ink">Back to the overview</button>}
          </header>
          {jobs.length ? <QueueList sections={sections} current={at} onOpen={open} /> : <AllClear loading={outbox.isPending} />}
          <div className="border-t border-line lg:hidden">{!target && <Briefing desk={desk} me={me} />}</div>
        </div>
      </section>
      <section aria-label={target ? "Working on" : "Overview"} className={cn("min-w-0 flex-1 lg:block", !target && "hidden")}>
        {target
          ? <JobPane at={target} done={place < 0 && !outbox.isPending} drafts={drafts} place={place} total={jobs.length} next={next} onNext={() => open(nextKey)} onStep={step} onClose={() => open(null)} onOpen={open} />
          : <Briefing desk={desk} me={me} />}
      </section>
    </div>
  );
}

const AllClear = ({ loading }: { loading: boolean }) => loading ? <SkeletonRows rows={3} className="px-6" /> : (
  <div className="flex items-start gap-3 px-6 py-7">
    <span aria-hidden className="grid size-9 shrink-0 place-items-center rounded-full bg-clear text-panel"><Check className="size-5" strokeWidth={3} /></span>
    <p className="pt-1.5 text-md">Nothing is late and nothing waits for you. New work shows up here by itself.</p>
  </div>
);

function FirstRun({ me }: { me: S["MeOut"] }) {
  const { steps, ready } = useSetup(me);
  const done = steps.filter((s) => s.done).length;
  return (
    <>
      <header className="bg-hull px-4 pb-8 pt-10 text-hull-ink md:pb-12 md:pt-16">
        <div className="mx-auto w-full max-w-3xl">
          <h1 className="text-3xl md:text-4xl">Welcome, {me.user.name.split(" ")[0]}. Four things to set up</h1>
          <p className="mt-3 max-w-xl text-lg text-hull-muted">After that, this page lists what needs you each morning: late replies, quotes to send, shipments going off plan, bills that are too high.</p>
        </div>
      </header>
      <div className="mx-auto w-full max-w-3xl px-4 py-8">
        <p className="num mb-2 font-medium" role="status">{ready ? `${done} of ${steps.length} done, in any order` : " "}</p>
        <SetupSteps steps={steps} />
      </div>
    </>
  );
}

const LoadingDesk = () => (
  <div role="status" aria-label="Loading your day" className="flex h-full">
    <div className="flex-1 lg:w-[348px] lg:flex-none xl:w-[400px]"><div className="h-36 bg-hull" /><SkeletonRows rows={7} className="px-6" /></div>
    <div className="hidden flex-1 bg-sea lg:block" />
  </div>
);
