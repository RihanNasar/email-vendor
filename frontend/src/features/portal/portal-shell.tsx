/** The frame around every page a vendor or customer opens from a link. No login, no app navigation. */
import { useEffect, type ReactNode } from "react";
import { AlertTriangle, Mail, Phone } from "lucide-react";
import { NAME } from "@/lib/brand";
import { ApiError, type S } from "@/api/client";
import { cn } from "@/lib/cn";
import { useNoIndex } from "@/lib/no-index";
import { Button, Skeleton } from "@/ui";

/** Paper is white whatever the theme, and the page is the document, not the site around it. */
const PRINT = `@media print {
  @page { size: A4; margin: 14mm 15mm; }
  :root, .dark {
    color-scheme: light;
    --ground: 255 255 255; --panel: 255 255 255; --sunken: 255 255 255; --ink: 13 27 42; --muted: 80 96 112;
    --line: 200 208 216; --edge: 124 139 152; --hull: 255 255 255; --hull-ink: 13 27 42; --hull-muted: 80 96 112;
  }
  body { print-color-adjust: exact; -webkit-print-color-adjust: exact; }
}`;

interface PortalShellProps {
  /** Undefined while loading: the frame shows a placeholder for the name. */
  company?: S["PublicCompany"];
  /** The page heading, and the browser tab. */
  title: string;
  /** One quiet line under the heading. */
  meta?: ReactNode;
  /** Sits right of the heading, under it on a phone. */
  actions?: ReactNode;
  /** `narrow` for a single form, `wide` for lists and documents with a side column. */
  width?: "narrow" | "wide";
  /** Full width, between the heading and the page. */
  banner?: ReactNode;
  children?: ReactNode;
}

export function PortalShell({ company, title, meta, actions, width = "wide", banner, children }: PortalShellProps) {
  useEffect(() => {
    const before = document.title;
    document.title = company ? `${title} | ${company.name}` : title;
    return () => { document.title = before; };
  }, [title, company]);
  useNoIndex();
  const column = cn("mx-auto w-full px-4 md:px-6 print:max-w-none print:px-0", width === "narrow" ? "max-w-[720px]" : "max-w-[1080px]");
  return (
    <div className="flex min-h-dvh flex-col bg-ground print:block print:min-h-0">
      <style>{PRINT}</style>
      <header className="on-hull bg-hull text-hull-ink">
        <div className={cn(column, "flex min-h-14 flex-wrap items-center justify-between gap-x-6 gap-y-1 py-2.5 print:min-h-0 print:pb-4 print:pt-0")}>
          {company
            ? <p className="min-w-0 break-words font-head text-[22px] leading-tight print:text-2xl">{company.name}</p>
            : <Skeleton className="h-6 w-44" />}
          {company && (
            <address className="flex flex-wrap gap-x-4 gap-y-0.5 text-sm not-italic text-hull-muted">
              {company.phone && <a href={`tel:${company.phone.replace(/[^\d+]/g, "")}`} className="inline-flex min-h-7 items-center gap-1.5 hover:text-hull-ink print:min-h-0"><Phone className="size-3.5" aria-hidden />{company.phone}</a>}
              {company.email && <a href={`mailto:${company.email}`} className="hidden min-h-7 items-center gap-1.5 hover:text-hull-ink sm:inline-flex print:inline-flex print:min-h-0"><Mail className="size-3.5" aria-hidden />{company.email}</a>}
            </address>
          )}
        </div>
      </header>
      <div className="on-hull border-t border-hull-deep bg-hull text-hull-ink">
        <div className={cn(column, "flex flex-wrap items-center justify-between gap-x-6 gap-y-3 pb-6 pt-5 md:pb-8 md:pt-7 print:pb-2 print:pt-4")}>
          <div className="min-w-0">
            <h1 className="text-2xl md:text-3xl">{title}</h1>
            {meta && <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-hull-muted">{meta}</div>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2 print:hidden">{actions}</div>}
        </div>
      </div>
      {banner}
      <main className={cn(column, "flex-1 py-4 md:py-6 print:py-2")}>{children}</main>
      <footer className="border-t border-line print:hidden">
        <div className={cn(column, "flex flex-wrap items-center justify-between gap-x-6 gap-y-1 py-4 text-sm text-muted")}>
          <p>This page is private to you. Anyone with the link can open it, so share it with care.</p>
          <p>Sent with {NAME}</p>
        </div>
      </footer>
    </div>
  );
}

/** The whole page when a link does not open: expired, wrong, or the server is not answering. */
export function PortalError({ error, retry }: { error: Error; retry?: () => void }) {
  const badLink = error instanceof ApiError && error.status >= 400 && error.status < 500;
  return (
    <main className="grid min-h-dvh place-items-center bg-hull p-4">
      <title>{badLink ? "This link does not open" : "This page did not load"}</title>
      <div className="w-full max-w-md rounded-md bg-panel px-6 py-8">
        <AlertTriangle className="size-7 text-muted" strokeWidth={1.5} aria-hidden />
        <h1 className="mt-3 text-2xl">{badLink ? "This link does not open" : "This page did not load"}</h1>
        <p className="mt-1.5 text-muted">{error.message}</p>
        {!badLink && <Button variant="primary" className="mt-5" onClick={retry ?? (() => window.location.reload())}>Try again</Button>}
      </div>
    </main>
  );
}

/** Shaped like a portal page, for while the first request is on its way. */
export function PortalLoading({ title = "Loading", width }: { title?: string; width?: PortalShellProps["width"] }) {
  return (
    <PortalShell title={title} width={width}>
      <div role="status" aria-label="Loading" className="space-y-4">
        <Skeleton className="h-40 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    </PortalShell>
  );
}
