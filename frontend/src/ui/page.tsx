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
  action: "bg-action-soft text-action",
};

export function Tag({ tone = "neutral", children, className, icon }: { tone?: Tone; children: ReactNode; className?: string; icon?: ReactNode }) {
  return (
    <span className={cn("inline-flex h-[22px] max-w-full shrink-0 items-center gap-1 rounded-sm px-1.5 text-xs font-medium [&_svg]:size-3.5 [&_svg]:shrink-0", TONE[tone], className)}>
      {icon}
      <span className="truncate">{children}</span>
    </span>
  );
}

/** Title row at the top of a page. `actions` sit right on desktop and wrap under the title on a phone. */
export function PageHeader({ title, meta, actions, children }: { title: ReactNode; meta?: ReactNode; actions?: ReactNode; children?: ReactNode }) {
  return (
    <header className="border-b border-line bg-panel px-4 pb-3 pt-4 md:px-6">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <div className="min-w-0 flex-1 basis-60">
          <h1 className="truncate text-2xl">{title}</h1>
          {meta && <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">{meta}</div>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {children && <div className="mt-3">{children}</div>}
    </header>
  );
}

export function PageBody({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("mx-auto w-full max-w-[1440px] p-4 md:p-6", className)}>{children}</div>;
}

export function Panel({ title, actions, children, className, flush }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; flush?: boolean }) {
  return (
    <section className={cn("min-w-0 rounded border border-line bg-panel", className)}>
      {(title || actions) && (
        <header className="flex min-h-11 flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-line px-4 py-1.5">
          <h2 className="text-lg">{title}</h2>
          {actions && <div className="flex items-center gap-1.5">{actions}</div>}
        </header>
      )}
      <div className={flush ? "" : "p-4"}>{children}</div>
    </section>
  );
}

/** Nothing to show. Say why, and offer the next step when there is one. */
export function Empty({ title, children, action, icon, className }: { title: string; children?: ReactNode; action?: ReactNode; icon?: ReactNode; className?: string }) {
  return (
    <div className={cn("mx-auto flex max-w-md flex-col items-center px-6 py-14 text-center", className)}>
      {icon && <div className="mb-3 text-edge [&_svg]:size-8 [&_svg]:stroke-[1.5]">{icon}</div>}
      <p className="font-head text-xl font-semibold">{title}</p>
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
        <div key={i} className="flex h-14 items-center gap-4 px-4">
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
      <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted" aria-hidden />
      <input type="search" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} aria-label={placeholder}
        className="h-9 w-full rounded border border-edge/60 bg-panel pl-8 pr-8 text-base hover:border-edge focus-visible:border-action focus-visible:ring-1 focus-visible:ring-offset-0 [&::-webkit-search-cancel-button]:hidden" />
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
      <div className={cn("num truncate font-head text-2xl font-semibold", tone === "over" && "text-over", tone === "clear" && "text-clear")}>{value || "–"}</div>
      {note && <div className="text-xs text-muted">{note}</div>}
    </div>
  );
}
