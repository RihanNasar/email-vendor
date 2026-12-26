/** The team's own Excel sheet: choose it, see what would change, take it over. Nothing is saved before the last button. */
import { useState, type DragEvent } from "react";
import { Check, FileSpreadsheet } from "lucide-react";
import { toast } from "sonner";
import { ApiError, call, client, form, type S } from "@/api/client";
import { keys, useAction } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { plural } from "@/lib/format";
import { Button, Dialog, Fold, Segmented, Select, Tag } from "@/ui";

type Sheet = S["JobSheetOut"];
type Choice = S["JobSheetChoice"];

export async function downloadSheet(view: "active" | "all") {
  try {
    const blob = await call(client.GET("/api/v1/shipments/sheet", { params: { query: { view } }, parseAs: "blob" }));
    const url = URL.createObjectURL(blob as Blob);
    const link = Object.assign(document.createElement("a"), { href: url, download: `Shipments ${new Date().toISOString().slice(0, 10)}.xlsx` });
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : "The file could not be made. Try again.");
  }
}

export function JobSheet({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange} size="xl" title="Read your job sheet" description="The Excel file you keep your jobs in, as it is. You see what would change before anything is saved.">
      {open && <Reader close={() => onOpenChange(false)} />}
    </Dialog>
  );
}

function Reader({ close }: { close: () => void }) {
  const [sheet, setSheet] = useState<Sheet | null>(null);
  const [over, setOver] = useState(false);
  const read = useAction({ run: (file: File) => call(client.POST("/api/v1/shipments/sheet", form({ file }))), onDone: setSheet });
  const again = useAction({ run: (body: Choice) => call(client.POST("/api/v1/shipments/sheet/{file_id}/preview", { params: { path: { file_id: sheet!.file_id } }, body })), onDone: setSheet });
  const [done, setDone] = useState(0);
  const apply = useAction({
    run: async (body: Choice) => {
      let created = 0, updated = 0;
      // Thousands of jobs go in steps. Each one carries on where the last stopped.
      for (;;) {
        const step = await call(client.POST("/api/v1/shipments/sheet/{file_id}/apply", { params: { path: { file_id: sheet!.file_id } }, body }));
        created += step.created; updated += step.updated; setDone(created + updated);
        if (!step.left || !(step.created + step.updated)) return { ...step, created, updated };
      }
    },
    refresh: [keys.shipments, keys.customers, keys.invoices],
  });
  const drop = (e: DragEvent) => { e.preventDefault(); setOver(false); const file = e.dataTransfer.files[0]; if (file) read.mutate(file); };

  if (apply.data) return <Done result={apply.data} close={close} />;
  if (!sheet) return (
    <label onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}
      className={cn("flex min-h-56 cursor-pointer flex-col items-center justify-center gap-2 rounded border border-dashed border-edge px-4 py-8 text-center hover:border-action has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-action", over && "border-action bg-action-soft")}>
      <FileSpreadsheet className="size-8 text-edge" strokeWidth={1.5} aria-hidden />
      <span className="text-md font-medium" role="status">{read.isPending ? "Reading it" : "Choose an Excel or CSV file"}</span>
      <span className="max-w-[46ch] text-sm text-muted">or drop it here. It needs one row with headings, and a job number, B/L, booking or container for each job.</span>
      <input type="file" accept=".xlsx,.xlsm,.csv" className="sr-only" disabled={read.isPending} onChange={(e) => { const file = e.target.files?.[0]; if (file) read.mutate(file); e.target.value = ""; }} />
    </label>
  );

  const columns = Object.fromEntries(sheet.columns.filter((c) => c.field).map((c) => [c.index, c.field!]));
  const now: Choice = { tab: sheet.tab, columns, day_first: sheet.dates_sure ? sheet.day_first : null };
  const todo = sheet.new + sheet.changed;
  const pick = (index: number, field: string) => {
    // One column for each thing: the one that had it lets go.
    const next = Object.fromEntries(Object.entries(columns).filter(([i, f]) => Number(i) !== index && f !== field));
    again.mutate({ ...now, columns: field ? { ...next, [index]: field } : next });
  };
  const label = (key: string | null | undefined) => sheet.fields.find((f) => f.key === key)?.label;
  const used = sheet.columns.filter((c) => c.field);
  return (
    <div className={cn("space-y-6", again.isPending && "opacity-60")} aria-busy={again.isPending}>
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="min-w-0">
          <p className="truncate text-sm text-muted">{sheet.filename}</p>
          <p className="font-head text-2xl" role="status">{sheet.problem ? "One thing is missing" : todo ? [sheet.new > 0 && plural(sheet.new, "new job"), sheet.changed > 0 && `${sheet.changed} changed`].filter(Boolean).join(", ") : "Nothing new in it"}</p>
          {!sheet.problem && <p className="text-muted">{[sheet.same > 0 && `${sheet.same} stay as they are`, sheet.skipped > 0 && `${plural(sheet.skipped, "row")} left out, see below`].filter(Boolean).join(", ")}</p>}
        </div>
        {sheet.tabs.length > 1 && <label className="flex items-center gap-2 text-sm">Tab<Select value={sheet.tab} onChange={(e) => again.mutate({ tab: e.target.value })}>{sheet.tabs.map((t) => <option key={t}>{t}</option>)}</Select></label>}
      </div>
      {sheet.problem && <p role="alert" className="rounded bg-flag-soft px-4 py-3 text-flag-text">{sheet.problem}</p>}
      {!sheet.dates_sure && (
        <div className="flex flex-wrap items-center gap-3 rounded bg-flag-soft px-4 py-3 text-flag-text"><p className="min-w-0 flex-1 basis-60">Dates like 05/02 can be read two ways. Which one is it here?</p>
          <Segmented label="How dates are written" value={sheet.day_first ? "day" : "month"} onChange={(v) => again.mutate({ ...now, day_first: v === "day" })} options={[{ value: "day", label: "5 February" }, { value: "month", label: "2 May" }]} /></div>
      )}
      <div className="border-t border-line">
        <Fold title="What each column is" note={`${used.length} of ${sheet.columns.length} used`} open={sheet.problem ? true : undefined}>
          <ul className="divide-y divide-line">{sheet.columns.map((c) => (
            <li key={c.index} className="grid items-center gap-x-4 gap-y-1 py-2 sm:grid-cols-[minmax(0,1fr)_220px]">
              <div className="min-w-0"><p className="truncate font-medium"><span className="mr-2 font-ref text-sm text-muted">{c.letter}</span>{c.title || "No heading"}</p><p className="truncate text-sm text-muted">{c.examples.join(", ")}</p></div>
              <Select aria-label={`Column ${c.letter}, ${c.title}`} value={c.field ?? ""} onChange={(e) => pick(c.index, e.target.value)}><option value="">Not used</option>{sheet.fields.map((f) => <option key={f.key} value={f.key}>{f.label}</option>)}</Select>
            </li>
          ))}</ul>
          <p className="py-3 text-sm text-muted">We remember this for the next time.</p>
        </Fold>
      </div>
      {sheet.rows.length > 0 && (
        <ul className="scroll-thin max-h-[42vh] divide-y divide-line overflow-y-auto border-b border-line" aria-label="What happens to each job">
          {sheet.rows.map((r) => (
            <li key={r.row} className="py-3">
              <p className="flex flex-wrap items-baseline gap-x-2 gap-y-1"><span className="num w-14 shrink-0 text-sm text-muted">Row {r.row}</span><span className="min-w-0 break-words font-medium">{r.title}</span>{r.action === "skipped" ? <Tag tone="flag">Left out</Tag> : r.action === "new" ? <Tag>New</Tag> : <span className="text-sm text-muted">{r.ref}</span>}</p>
              {[...r.says.map((t) => [t, "text-ink"]), ...r.notes.map((t) => [t, "text-flag-text"])].map(([text, tone], i) => <p key={i} className={cn("break-words text-sm sm:pl-16", tone)}>{text}</p>)}
            </li>
          ))}
          {sheet.more > 0 && <li className="py-3 text-sm text-muted">And {sheet.more} more</li>}
        </ul>
      )}
      <div className="flex flex-wrap items-center justify-end gap-2">
        <p className="mr-auto text-sm text-muted">{apply.isPending && done > 0 ? `${done} done, going on` : <>Empty cells change nothing here{label("eta") && ", and dates a shipping line moved stay moved"}.</>}</p>
        <Button variant="ghost" onClick={() => { setSheet(null); read.reset(); }}>Another file</Button>
        <Button variant="primary" disabled={Boolean(sheet.problem) || !sheet.dates_sure || !todo || again.isPending} loading={apply.isPending} onClick={() => apply.mutate(now)}>{todo ? `Take over ${plural(todo, "job")}` : "Nothing to take over"}</Button>
      </div>
    </div>
  );
}

function Done({ result, close }: { result: S["JobSheetResult"]; close: () => void }) {
  return (
    <div role="status">
      <p className="flex items-center gap-2 font-head text-xl"><Check className="size-5 text-clear" aria-hidden />{plural(result.created, "shipment")} added, {result.updated} changed</p>
      <p className="mt-1 max-w-prose text-muted">Change the sheet and choose it again whenever you like. Only cells somebody changed are taken over.</p>
      {result.skipped.length > 0 && <>
        <p className="mt-5 font-medium">{plural(result.skipped.length, "row")} left out</p>
        <ul className="scroll-thin mt-2 max-h-60 divide-y divide-line overflow-y-auto border-y border-line text-sm">{result.skipped.map((x) => <li key={x.row} className="py-2"><span className="num text-muted">Row {x.row}</span> {x.title}<span className="block text-flag-text">{x.why}</span></li>)}</ul>
      </>}
      <div className="mt-5 flex justify-end"><Button variant="primary" onClick={close}>Done</Button></div>
    </div>
  );
}
