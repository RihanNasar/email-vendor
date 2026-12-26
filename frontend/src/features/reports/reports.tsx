import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { BarChart3, Download } from "lucide-react";
import { call, client } from "@/api/client";
import { keys } from "@/api/hooks";
import { useUrlFilters } from "@/features/vendors/table-tools";
import { cn } from "@/lib/cn";
import { daysUntil, fmtDate } from "@/lib/format";
import { Button, Empty, ErrorState, PageBody, PageHeader, Segmented, Skeleton } from "@/ui";
import { AiCost, Earnings, Origins, Savings, Speed, WeeklyTable, Wins } from "./sections";
import { downloadCsv, sinceStart } from "./weekly";

const PERIODS = [{ value: "30", label: "30 days" }, { value: "90", label: "90 days" }, { value: "365", label: "1 year" }] as const;

export function Reports() {
  const [params, set] = useUrlFilters();
  const days = PERIODS.find((p) => p.value === params.get("days"))?.value ?? "90";
  const report = useQuery({
    queryKey: [...keys.reports, days],
    queryFn: () => call(client.GET("/api/v1/reports", { params: { query: { days: Number(days) } } })),
    select: (r) => ({ ...r, weekly: sinceStart(r.weekly) }),
    placeholderData: (previous) => previous,
  });
  const r = report.data;
  let content: ReactNode;
  if (report.isPending) content = <Loading />;
  else if (report.isError) content = <ErrorState error={report.error} retry={() => void report.refetch()} />;
  else if (!r || (!r.requests && !r.ai_calls && !r.revenue))
    content = <div className="card"><Empty icon={<BarChart3 />} example={[["How fast do you quote?", "Half go out faster than this", "15% faster than before", "3 h"], ["How much do you win?", "Quotes your customers accepted", "24 of 34 decided", "71%"], ["What did checking save?", "Billed over the agreed price", "On 4 invoices", "USD 980"]]} title={days === "365" ? "Nothing to report for the last year" : `Nothing to report for the last ${days} days`} action={days !== "365" && <Button onClick={() => set({ days: "365" })}>Look at the last year</Button>}>Numbers appear here once requests come in and you send quotes.</Empty></div>;
  else content = <><Speed report={r} /><Wins report={r} /><Earnings report={r} /><Origins report={r} /><Savings report={r} /><AiCost report={r} /><WeeklyTable report={r} /></>;

  return (
    <>
      <PageHeader title="Reports" actions={r && r.weekly.length > 0 && <Button icon={<Download className="size-4" />} onClick={() => downloadCsv(r.weekly, r.days)}>Download weekly CSV</Button>}>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <Segmented label="Period" value={days} onChange={(v) => set({ days: v === "90" ? null : v })} options={[...PERIODS]} />
          {r && r.weekly.length > 0 && -daysUntil(r.weekly[0].week) < r.days - 14 && <p className="text-hull-muted">Your records start in the week of {fmtDate(r.weekly[0].week)}</p>}
        </div>
      </PageHeader>
      <PageBody>
        <div className={cn(report.isPlaceholderData && "opacity-60 transition-opacity")}>{content}</div>
      </PageBody>
    </>
  );
}

const Loading = () => (
  <div role="status" aria-label="Loading" className="divide-y divide-line">
    {[0, 1, 2].map((i) => <div key={i} className="grid gap-8 py-7 lg:grid-cols-[2fr_3fr]"><div className="space-y-3"><Skeleton className="h-4 w-40" /><Skeleton className="h-10 w-56" /><Skeleton className="h-4 w-full" /></div><Skeleton className="h-52" /></div>)}
  </div>
);
