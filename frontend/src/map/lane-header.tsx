import type { ReactNode } from "react";
import { cn } from "@/lib/cn";
import { RouteMap, type Lane } from "./index";
import { locate } from "./places";

/** The head of a quote or shipment. With `lane`, the way it travels is drawn beneath, white on white. */
export function LaneHeader({ lane, title, meta, actions, children, back }: { lane?: Lane; title: ReactNode; meta?: ReactNode; actions?: ReactNode; children?: ReactNode; back?: ReactNode }) {
  const known = Boolean(lane && locate(lane.from) && locate(lane.to));
  return (
    <header className="mx-auto w-full max-w-[920px] px-5 pt-6 @container md:px-10 md:pt-10">
      {back && <div className="mb-6 text-muted">{back}</div>}
      <h1 className="max-w-full break-words text-[32px] leading-[38px] @2xl:text-3xl">{title}</h1>
      {meta && <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-muted">{meta}</div>}
      {(children || actions) && (
        <div className="mt-8 flex flex-wrap items-end justify-between gap-x-8 gap-y-5">
          <div className="min-w-0">{children}</div>
          {actions && <div className="flex flex-wrap items-center gap-1 sm:gap-2">{actions}</div>}
        </div>
      )}
      {known && lane && <RouteMap lanes={[{ ...lane, strong: true, href: undefined }]} className={cn("mt-8 h-[180px] rounded-lg @2xl:h-[260px]")} inset={{ top: 44, bottom: 44, left: 90, right: 90 }} label={`Map of the usual route from ${lane.from} to ${lane.to}`} />}
    </header>
  );
}
