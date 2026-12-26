import { createContext, useContext, useId, useState, type ReactNode } from "react";
import { AlertTriangle, Plus, Search, X } from "lucide-react";
import { cn } from "@/lib/cn";
import { Button } from "./button";

export type Tone = "neutral" | "flag" | "over" | "clear" | "transit" | "action";

/** Most states are only words. A tint is kept for the two that need somebody. */
const TONE: Record<Tone, string> = {
  neutral: "text-muted",
  flag: "rounded-full bg-flag-soft px-2.5 text-flag-text",
  over: "rounded-full bg-over-soft px-2.5 text-over",
  clear: "text-clear",
  transit: "text-muted",
  action: "text-ink",
};

export function Tag({ tone = "neutral", children, className, icon }: { tone?: Tone; children: ReactNode; className?: string; icon?: ReactNode }) {
  return (
    <span className={cn("tag inline-flex h-6 max-w-full shrink-0 items-center gap-1 text-sm [&_svg]:size-3.5 [&_svg]:shrink-0", TONE[tone], className)}>
      {icon}
      <span className="truncate">{children}</span>
    </span>
  );
}

/** The head of a page: its name, one quiet line, what you can do. Room above it is part of the design. */
export function PageHeader({ title, meta, actions, children }: { title: ReactNode; meta?: ReactNode; actions?: ReactNode; children?: ReactNode }) {
  return (
    <header className="mx-auto w-full max-w-[1280px] px-5 pb-4 pt-6 md:px-10 md:pb-6 md:pt-9">
      <div className="flex flex-wrap items-end gap-x-6 gap-y-4">
        <div className="min-w-0 flex-1 basis-40">
          <h1 className="break-words text-[32px] leading-[38px] md:text-3xl">{title}</h1>
          {meta && <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-muted">{meta}</div>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {children && <div className="mt-6 md:mt-7">{children}</div>}
    </header>
  );
}

export function PageBody({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("mx-auto w-full max-w-[1280px] px-5 pb-20 pt-2 md:px-10 md:pb-24", className)}>{children}</div>;
}

const InFold = createContext(false);

/** A section of a page. Inside a `Fold` the title is already on the line that opened it. */
export function Panel({ title, actions, children, className, flush }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; flush?: boolean }) {
  const folded = useContext(InFold);
  return (
    <section className={cn("sheet min-w-0", className)}>
      {(title || actions) && (!folded || actions) && (
        <header className={cn("flex min-h-14 flex-wrap items-center gap-x-3 gap-y-1 py-2", folded ? "min-h-0 pb-4 pt-0" : "justify-between")}>
          {!folded && <h2 className="text-xl">{title}</h2>}
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={cn(!flush && (title || actions ? "pb-5 pt-1" : "py-5"))}>{children}</div>
    </section>
  );
}

/** One line that says what is in it and how it stands. Everything that is not the decision of the moment waits in one of these. */
export function Fold({ title, note, children, open, onOpenChange }: { title: string; note?: ReactNode; children: ReactNode; open?: boolean; onOpenChange?: (open: boolean) => void }) {
  const id = useId();
  const [own, setOwn] = useState(false);
  const on = open ?? own;
  // Stays in place once opened, so nothing half typed is lost by closing it.
  const [used, setUsed] = useState(on);
  if (on && !used) setUsed(true);
  return (
    <section className="fold border-b border-line">
      <h2>
        <button type="button" aria-expanded={on} aria-controls={id} onClick={() => { setOwn(!on); onOpenChange?.(!on); }} className="group flex min-h-16 w-full items-center gap-4 rounded-sm py-3 text-left">
          <span className={cn("flex-1 text-lg", note && "whitespace-nowrap")}>{title}</span>
          {note && <span className="num min-w-0 truncate font-sans text-base font-normal tracking-normal text-muted">{note}</span>}
          <Plus className={cn("size-5 shrink-0 stroke-[1.5] text-muted transition-transform duration-200 group-hover:text-ink", on && "rotate-45")} aria-hidden />
        </button>
      </h2>
      <div id={id} hidden={!on} className="pb-10 pt-2">{used && <InFold.Provider value>{children}</InFold.Provider>}</div>
    </section>
  );
}

/** What stands beside the work: details, contacts, history. One tinted surface, sections split by lines. */
export const Aside = ({ children, className, label }: { children: ReactNode; className?: string; label?: string }) => (
  <aside aria-label={label} className={cn("min-w-0 divide-y divide-line self-start [&>*]:py-5 [&_h2]:mb-2 [&_h2]:text-lg", className)}>{children}</aside>
);

/** Nothing to show. Say why, and offer the next step when there is one. `example` is what it will look like: name, detail, state, figure. */
export function Empty({ title, children, action, icon, className, example }: { title: string; children?: ReactNode; action?: ReactNode; icon?: ReactNode; className?: string; example?: [string, string, string, string][] }) {
  if (example)
    return (
      <div className={cn("grid items-center gap-x-14 gap-y-10 py-8 md:py-12 lg:grid-cols-[minmax(0,0.7fr)_minmax(0,1fr)]", className)}>
        <div>
          {icon && <div className="mb-4 grid size-12 place-items-center rounded-full bg-sunken [&_svg]:size-5">{icon}</div>}
          <p className="font-head text-2xl">{title}</p>
          {children && <div className="mt-2 max-w-[44ch] text-md text-muted">{children}</div>}
          {action && <div className="mt-6 flex flex-wrap gap-2">{action}</div>}
        </div>
        <figure className="min-w-0">
          <figcaption className="pb-2 text-sm text-muted">An example of what you will see</figcaption>
          <ul className="select-none divide-y divide-line rounded-md border border-dashed border-line px-5 opacity-75">
            {example.map(([name, detail, state, figure]) => (
              <li key={name + figure} className="flex items-center gap-4 py-3.5">
                <span className="min-w-0 flex-1"><span className="block truncate font-medium">{name}</span><span className="block truncate text-sm text-muted">{detail}</span></span>
                <span className="hidden min-w-0 flex-1 truncate text-sm text-muted sm:block">{state}</span><span className="num shrink-0">{figure}</span>
              </li>
            ))}
          </ul>
        </figure>
      </div>
    );
  return (
    <div className={cn("mx-auto flex max-w-md flex-col items-center px-6 py-20 text-center", className)}>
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
      <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted" aria-hidden />
      <input type="search" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} aria-label={placeholder}
        className="h-10 w-full rounded-full border border-line bg-panel/60 pl-10 pr-8 text-base hover:border-edge focus-visible:border-action focus-visible:ring-1 focus-visible:ring-offset-0 [&::-webkit-search-cancel-button]:hidden" />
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
      <div className={cn("num truncate font-head text-2xl ", tone === "over" && "text-over", tone === "clear" && "text-clear")}>{value || "–"}</div>
      {note && <div className="text-xs text-muted">{note}</div>}
    </div>
  );
}

export interface Figure { label: string; value: ReactNode; note?: string; tone?: "over" | "flag"; onClick?: () => void }

/** Four answers above a list, so the page says how it stands before anyone reads a row. Press one to see only those. */
export function Figures({ items, className }: { items: Figure[]; className?: string }) {
  return (
    <div className={cn("card !p-0 mb-5 grid grid-cols-2 lg:grid-cols-4", className)}>
      {items.map((f, i) => {
        const box = cn("min-w-0 border-line px-5 py-4 text-left md:px-7 md:py-5", i % 2 && "border-l", i > 1 && "max-lg:border-t", i === 2 && "lg:border-l");
        const body = <><span className="block text-sm text-muted">{f.label}</span><span className={cn("num mt-0.5 block truncate font-head text-2xl", f.tone === "over" && "text-over", f.tone === "flag" && "text-flag-text")}>{f.value}</span>{f.note && <span className="block truncate text-sm text-muted">{f.note}</span>}</>;
        return f.onClick ? <button key={f.label} type="button" onClick={f.onClick} className={cn(box, "transition-colors hover:bg-ground focus-visible:ring-inset focus-visible:ring-offset-0")}>{body}</button> : <div key={f.label} className={box}>{body}</div>;
      })}
    </div>
  );
}
