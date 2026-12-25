import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { ShieldAlert } from "lucide-react";
import { cn } from "@/lib/cn";
import { daysUntil, timeLeft } from "@/lib/format";
import type { Job, Section } from "./queue";

/** One line for everything, whatever it is. Opening one shows it beside the list, ready to finish. */
export function QueueList({ sections, current, onOpen }: { sections: Section[]; current: string | null; onOpen: (key: string) => void }) {
  const list = useRef<HTMLDivElement>(null);
  // Follow J and K when they move past the edge.
  useEffect(() => { list.current?.querySelector('[aria-current="true"]')?.scrollIntoView({ block: "nearest" }); }, [current]);
  return (
    <div ref={list} className="pb-6">
      {sections.map((s) => (
        <section key={s.key} aria-labelledby={`queue-${s.key}`}>
          <header className="sticky top-0 z-10 flex items-baseline gap-2 bg-ground/95 px-5 pb-1.5 pt-5 lg:px-6">
            <h2 id={`queue-${s.key}`} className={cn("text-lg", s.key === "late" && "text-over")}>{s.label}</h2>
            <span className="num text-muted">{s.jobs.length}</span>
            {s.key === "approve" && s.jobs.length > 2 && <Link to="/approvals" className="ml-auto text-sm font-semibold underline decoration-edge/60 underline-offset-[3px] hover:decoration-ink">Send several at once</Link>}
          </header>
          <ul>{s.jobs.map((job) => <QueueRow key={job.key} job={job} current={job.key === current} onOpen={onOpen} />)}</ul>
        </section>
      ))}
    </div>
  );
}

function QueueRow({ job, current, onOpen }: { job: Job; current: boolean; onOpen: (key: string) => void }) {
  const suspicious = /suspicious/i.test(job.title); // may be fraud: must never pass for an ordinary reply
  const left = job.due_at ? remaining(job.due_at) : null;
  const said = `${job.title} ${job.detail}`;
  return (
    <li className="px-2 lg:px-3">
      <button type="button" aria-current={current || undefined} onClick={() => onOpen(job.key)}
        className={cn("block w-full rounded px-3 py-2.5 text-left focus-visible:ring-inset focus-visible:ring-offset-0", current ? "bg-hull text-hull-ink" : "hover:bg-sunken")}>
        <span className="flex items-start gap-3">
          <span className="min-w-0 flex-1 text-md font-semibold leading-snug">{suspicious && <ShieldAlert className="mr-1.5 inline size-[17px] -translate-y-px text-over" aria-label="Warning" />}{job.title}</span>
          {left && <span className={cn("num shrink-0 pt-px text-sm font-semibold", left.late ? "text-over" : left.close ? "text-flag-text" : current ? "text-hull-muted" : "text-muted")}>{left.text}</span>}
        </span>
        <span className={cn("mt-0.5 line-clamp-1 text-sm", current ? "text-hull-muted" : "text-muted")}>{job.kind !== "draft" && job.party && !said.includes(job.party) && `${job.party}: `}{job.detail}</span>
      </button>
    </li>
  );
}

/** Things due by the end of a day are counted in days, everything else in hours. */
function remaining(due: string): { text: string; late: boolean; close: boolean } {
  if (due.endsWith("T23:59:00Z")) {
    const days = daysUntil(due.slice(0, 10));
    return { text: days === 0 ? "Today" : days < 0 ? `${-days}d late` : `${days}d`, late: days < 0, close: days === 0 };
  }
  const { text, level } = timeLeft(due);
  return { text: text.replace(/ over$/, " late").replace(/ left$/, ""), late: level === "over", close: !/d left$/.test(text) };
}
