import { useRef, useState, type DragEvent } from "react";
import { Check, Download, FileUp } from "lucide-react";
import { call, client, form } from "@/api/client";
import { keys, useAction } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { fmtSize, plural } from "@/lib/format";
import { Button, buttonClass, Dialog } from "@/ui";

const COLUMNS: [string, string][] = [
  ["Email", "Needed. Matches vendors you already have"],
  ["Company", "Needed for new vendors"],
  ["Contact", "Who you talk to"],
  ["Phone", ""],
  ["Kind", "Carrier, forwarder, trucker, customs broker, warehouse, supplier or dealer"],
  ["Address", ""],
  ["Rating", "1 to 5"],
  ["Notes", ""],
];
const TEMPLATE = "Company,Contact,Email,Phone,Kind,Address,Rating,Notes\r\nExample Haulage,Jo Example,rates@haulage.example,+971 4 000 0000,Trucker,Jebel Ali Free Zone,4,Delete this row before you import\r\n";

export function ImportDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange} size="lg" title="Import vendors" description="From a spreadsheet saved as CSV. Vendors you already have are updated, never doubled.">
      <Importer close={() => onOpenChange(false)} />
    </Dialog>
  );
}

function Importer({ close }: { close: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [over, setOver] = useState(false);
  const run = useAction({
    run: (f: File) => call(client.POST("/api/v1/partners/import", form({ file: f }))),
    refresh: [keys.partners],
  });
  const drop = (e: DragEvent) => { e.preventDefault(); setOver(false); const f = e.dataTransfer.files[0]; if (f) { setFile(f); run.reset(); } };

  if (run.data) {
    const { created, updated, errors } = run.data;
    return (
      <div role="status">
        <p className="flex items-center gap-2 font-head text-xl font-semibold"><Check className="size-5 text-clear" aria-hidden />{plural(created, "vendor")} added, {updated} updated</p>
        {errors.length > 0 && (
          <div className="mt-4">
            <p className="font-medium">{plural(errors.length, "row")} skipped. Fix these in your file and import it again; the rest will not be doubled.</p>
            <ul className="scroll-thin mt-2 max-h-60 divide-y divide-line overflow-y-auto rounded border border-line text-sm">{errors.map((e, i) => <li key={i} className="px-3 py-2">{e}</li>)}</ul>
          </div>
        )}
        <div className="mt-5 flex justify-end gap-2">
          {errors.length > 0 && <Button onClick={() => { setFile(null); run.reset(); }}>Import another file</Button>}
          <Button variant="primary" onClick={close}>Done</Button>
        </div>
      </div>
    );
  }
  return (
    <div className="grid gap-6 md:grid-cols-2">
      <div>
        <label onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}
          className={cn("flex min-h-44 cursor-pointer flex-col items-center justify-center gap-2 rounded border border-dashed border-edge px-4 py-6 text-center hover:border-action has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-action", over && "border-action bg-action-soft")}>
          <FileUp className="size-7 text-edge" strokeWidth={1.5} aria-hidden />
          {file ? <span className="min-w-0 max-w-full break-words font-medium">{file.name} <span className="font-normal text-muted">{fmtSize(file.size)}</span></span> : <span className="font-medium">Choose a CSV file</span>}
          <span className="text-sm text-muted">{file ? "Click to choose a different one" : "or drop it here"}</span>
          <input ref={input} type="file" accept=".csv,text/csv" className="sr-only" onChange={(e) => { setFile(e.target.files?.[0] ?? null); run.reset(); }} />
        </label>
        <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
          <a className={buttonClass("ghost", "md", "-ml-3")} download="vendors-template.csv" href={`data:text/csv;charset=utf-8,${encodeURIComponent(TEMPLATE)}`}><Download className="size-4" aria-hidden />Get a template</a>
          <Button variant="primary" disabled={!file} loading={run.isPending} onClick={() => file && run.mutate(file)}>Import vendors</Button>
        </div>
      </div>
      <div>
        <h3 className="text-lg">Columns we read</h3>
        <dl className="mt-1 divide-y divide-line text-sm">
          {COLUMNS.map(([name, help]) => <div key={name} className="flex gap-3 py-1.5"><dt className="w-20 shrink-0 font-medium">{name}</dt><dd className="text-muted">{help || "Optional"}</dd></div>)}
        </dl>
        <p className="mt-2 text-sm text-muted">Any order. Other columns are ignored.</p>
      </div>
    </div>
  );
}
