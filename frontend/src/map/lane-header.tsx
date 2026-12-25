import type { ReactNode } from "react";
import { cn } from "@/lib/cn";
import { RouteMap, type Lane } from "./index";
import { locate } from "./places";

/**
 * The head of anything that travels: the lane it is on, drawn, beside what it is.
 * The sea and the header are one colour, so the chart has no edge.
 */
export function LaneHeader({ lane, title, meta, actions, children, back }: { lane: Lane; title: ReactNode; meta?: ReactNode; actions?: ReactNode; children?: ReactNode; back?: ReactNode }) {
  const known = Boolean(locate(lane.from) && locate(lane.to));
  return (
    <header className="on-hull relative overflow-hidden bg-hull text-hull-ink @container">
      {known && (
        <div className="absolute inset-y-0 right-0 hidden w-[54%] @3xl:block" style={{ maskImage: "linear-gradient(90deg, transparent, #000 34%)" }}>
          <RouteMap lanes={[{ ...lane, strong: true, href: undefined }]} className="h-full" inset={{ top: 40, bottom: 40, left: 150, right: 84 }} label={`Map of the usual route from ${lane.from} to ${lane.to}`} />
        </div>
      )}
      <div className="relative mx-auto max-w-[1504px] px-4 pb-5 pt-4 md:px-8 md:pb-7 md:pt-5">
        <div className={cn("flex flex-col items-start", known && "@3xl:min-h-[210px] @3xl:max-w-[50%]")}>
          {back && <div className="mb-3 text-hull-muted">{back}</div>}
          <h1 className="max-w-full break-words text-2xl @3xl:text-3xl">{title}</h1>
          {meta && <div className="mt-2.5 flex max-w-full flex-wrap items-center gap-x-3.5 gap-y-1.5 text-hull-muted">{meta}</div>}
          {children}
          {actions && <div className="mt-auto flex flex-wrap items-center gap-2 pt-5">{actions}</div>}
        </div>
      </div>
    </header>
  );
}
