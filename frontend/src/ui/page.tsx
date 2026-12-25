import type { ReactNode } from "react";
import { AlertTriangle, Search, X } from "lucide-react";
import { cn } from "@/lib/cn";
import { Button } from "./button";

export type Tone = "neutral" | "flag" | "over" | "clear" | "transit" | "action";

const TONE: Record<Tone, string> = {
  neutral: "bg-ink/[0.07] text-ink",
  flag: "bg-flag-soft text-flag-text",
  over: "bg-over-soft text-over",
  clear: "bg-clear-soft text-clear",
  transit: "bg-transit-soft text-transit",
  action: "bg-action/10 text-action",
};

export function Tag({ tone = "neutral", children, className, icon }: { tone?: Tone; children: ReactNode; className?: string; icon?: ReactNode }) {
  return (
    <span className={cn("tag inline-flex h-6 max-w-full shrink-0 items-center gap-1 rounded-sm px-2 text-xs font-semibold [&_svg]:size-3.5 [&_svg]:shrink-0", TONE[tone], className)}>
      {icon}
      <span className="truncate">{children}</span>
    </span>
  );
}

/** The blue head of a page: what it is, the few facts that matter, what you can do. `actions` wrap under the title on a phone. */
export function PageHeader({ title, meta, actions, children }: { title: ReactNode; meta?: ReactNode; actions?: ReactNode; children?: ReactNode }) {
  return (
    <header className="on-hull bg-hull px-4 pb-4 pt-5 text-hull-ink md:px-8 md:pb-6 md:pt-7">
      <div className="mx-auto max-w-[1440px]">
        <div className="flex flex-wrap items-end gap-x-6 gap-y-3">
          <div className="min-w-0 flex-1 basis-60">
            <h1 className="break-words text-2xl md:text-3xl">{title}</h1>
            {meta && <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-hull-muted">{meta}</div>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </div>
        {children && <div className="mt-4 md:mt-5">{children}</div>}
      </div>
    </header>
  );
}

export function PageBody({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("mx-auto w-full max-w-[1504px] px-4 py-5 md:px-8 md:py-7", className)}>{children}</div>;
}

/** A section of a page: a strong rule and a title. Deliberately not a box, so tables and forms can use the full width. */
export function Panel({ title, actions, children, className, flush }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; flush?: boolean }) {
  return (
    <section className={cn("sheet min-w-0", className)}>
      {(title || actions) && (
        <header className="flex min-h-12 flex-wrap items-center justify-between gap-x-3 gap-y-1 py-2">
          <h2 className="text-xl">{title}</h2>
          {actions && <div className="flex items-center gap-1.5">{actions}</div>}
        </header>
      )}
      <div className={cn(flush ? (title || actions) && "border-t border-line" : title || actions ? "pb-4 pt-1" : "py-4")}>{children}</div>
    </section>
  );
}

/** What stands beside the work: details, contacts, history. One tinted surface, sections split by lines. */
export const Aside = ({ children, className, label }: { children: ReactNode; className?: string; label?: string }) => (
  <aside aria-label={label} className={cn("min-w-0 divide-y divide-line self-start rounded-md bg-sunken px-5 [&>*]:py-5 [&_h2]:mb-2 [&_h2]:text-lg", className)}>{children}</aside>
);

/** Nothing to show. Say why, and offer the next step when there is one. */
export function Empty({ title, children, action, icon, className }: { title: string; children?: ReactNode; action?: ReactNode; icon?: ReactNode; className?: string }) {
  return (
    <div className={cn("mx-auto flex max-w-md flex-col items-center px-6 py-14 text-center", className)}>
      {icon && <div className="mb-3 text-edge [&_svg]:size-8 [&_svg]:stroke-[1.5]">{icon}</div>}
      <p className="font-head text-xl">{title}</p>
      {children && <div className="mt-1.5 text-muted">{children}</div>}
      {action && <div className="mt-5 flex flex-wrap justify-center gap-2">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, retry }: { error: Error; retry?: () => void }) {
  return (
    <Empty icon={<AlertTriangle />} title="This did not load" action={retry && <Button onClick={retry}>Try again</Button>}>
      {error.message}
    </Empty>
  );
}

export const Skeleton = ({ className }: { className?: string }) => <div className={cn("animate-pulse rounded-sm bg-ink/[0.08]", className)} />;

export function SkeletonRows({ rows = 6, className }: { rows?: number; className?: string }) {
  return (
    <div className={cn("divide-y divide-line", className)} role="status" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="flex h-14 items-center gap-4 px-1">
          <Skeleton className="h-3.5 w-24" />
          <Skeleton className="h-3.5 flex-1" />
          <Skeleton className="h-3.5 w-16" />
        </div>
      ))}
    </div>
  );
}

export function SearchBox({ value, onChange, placeholder, className }: { value: string; onChange: (value: string) => void; placeholder: string; className?: string }) {
  return (
    <div className={cn("relative", className)}>
      <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted" aria-hidden />
      <input type="search" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} aria-label={placeholder}
        className="h-10 w-full rounded border border-edge/60 bg-panel pl-9 pr-8 text-base hover:border-edge focus-visible:border-action focus-visible:ring-1 focus-visible:ring-offset-0 [&::-webkit-search-cancel-button]:hidden" />
      {value && (
        <button type="button" onClick={() => onChange("")} aria-label="Clear search" className="absolute right-1.5 top-1/2 grid size-6 -translate-y-1/2 place-items-center rounded-sm text-muted hover:text-ink">
          <X className="size-4" />
        </button>
      )}
    </div>
  );
}

/** One number with its label. Use sparingly: a row of these is not a dashboard. */
export function Stat({ label, value, note, tone }: { label: string; value: ReactNode; note?: ReactNode; tone?: Tone }) {
  return (
    <div className="min-w-0">
      <div className="text-sm text-muted">{label}</div>
      <div className={cn("num truncate font-head text-2xl md:text-[30px] md:leading-9", tone === "over" && "text-over", tone === "clear" && "text-clear")}>{value || "–"}</div>
      {note && <div className="text-xs text-muted">{note}</div>}
    </div>
  );
}
