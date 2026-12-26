import { useState } from "react";
import { ShieldAlert } from "lucide-react";
import { Link } from "react-router-dom";
import { cn } from "@/lib/cn";
import { daysUntil, plural, timeLeft } from "@/lib/format";
import { Fold } from "@/ui";
import type { Job, Section } from "./queue";

const FEW = 5;

/** The first group is open, short enough to take in at a glance. The others are one line each until you want them. */
export function QueueList({ sections, onOpen }: { sections: Section[]; onOpen: (key: string) => void }) {
  const [first, ...rest] = sections;
  return (
    <>
      <section aria-labelledby={`queue-${first.key}`} className="relief mb-6 px-2 pb-2 pt-5 md:px-4 md:pb-4 md:pt-6">
        <h2 id={`queue-${first.key}`} className={cn("px-3 pb-2 text-base tracking-normal", first.key === "late" ? "text-over" : "text-muted")}>{first.label}</h2>
        <Rows section={first} onOpen={onOpen} />
      </section>
      {rest.map((s) => (
        <Fold key={s.key} title={s.label} note={s.jobs.length}>
          <div className="-mx-3"><Rows section={s} onOpen={onOpen} /></div>
        </Fold>
      ))}
    </>
  );
}

function Rows({ section, onOpen }: { section: Section; onOpen: (key: string) => void }) {
  const [all, setAll] = useState(false);
  const more = section.jobs.length - FEW;
  const foot = "rounded-sm text-sm text-muted hover:text-ink";
  return (
    <>
      <ul>{(all ? section.jobs : section.jobs.slice(0, FEW)).map((job) => <QueueRow key={job.key} job={job} onOpen={onOpen} />)}</ul>
      {(more > 0 || (section.key === "approve" && section.jobs.length > 2)) && (
        <p className="flex gap-6 px-3 pb-1 pt-3">
          {more > 0 && <button type="button" className={foot} onClick={() => setAll(!all)}>{all ? "Show fewer" : `${plural(more, "more", "more")}`}</button>}
          {section.key === "approve" && section.jobs.length > 2 && <Link to="/approvals" className={foot}>Send several at once</Link>}
        </p>
      )}
    </>
  );
}

function QueueRow({ job, onOpen }: { job: Job; onOpen: (key: string) => void }) {
  const suspicious = /suspicious/i.test(job.title); // may be fraud: must never pass for an ordinary reply
  const left = job.due_at ? remaining(job.due_at) : null;
  return (
    <li>
      <button type="button" onClick={() => onOpen(job.key)} className="flex w-full items-baseline gap-4 rounded px-3 py-3 text-left transition-colors hover:bg-sunken/60">
        <span className="min-w-0 flex-1 sm:truncate">
          <span className="font-medium">{suspicious && <ShieldAlert className="mr-1.5 inline size-[17px] -translate-y-px text-over" aria-label="Warning" />}{job.title}</span>
          <span className="ml-2.5 text-muted max-sm:ml-0 max-sm:line-clamp-1 max-sm:text-sm">{job.detail.replace(/, due .+ ago$/, "")}</span>
        </span>
        {left && <span className={cn("num shrink-0 text-sm", left.close ? "text-flag-text" : "text-muted")}>{left.text}</span>}
      </button>
    </li>
  );
}

/** Things due by the end of a day are counted in days, everything else in hours. */
function remaining(due: string): { text: string; close: boolean } {
  if (due.endsWith("T23:59:00Z")) {
    const days = daysUntil(due.slice(0, 10));
    return { text: days === 0 ? "Today" : days < 0 ? `${-days}d` : `${days}d`, close: days === 0 };
  }
  const { text, level } = timeLeft(due);
  return { text: text.replace(/ over$/, "").replace(/ left$/, ""), close: level !== "over" && !/d left$/.test(text) };
}
