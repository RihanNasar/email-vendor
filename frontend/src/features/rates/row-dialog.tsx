import { useState, type FormEvent } from "react";
import { Plus, X } from "lucide-react";
import type { S } from "@/api/client";
import { CURRENCIES } from "@/lib/labels";
import { Button, Dialog, Field, FileChip, IconButton, Input, Select } from "@/ui";

type Sheet = S["RateSheetOut"];
type Lane = Sheet["rows"][number];
type General = Sheet["general"][number];
type Per = Lane["charges"][number]["per"];
export type RowIn = S["RateRowIn"];
const PER: [Per, string][] = [["container", "per container"], ["kg", "per kg"], ["cbm", "per cbm"], ["shipment", "per shipment"]];
const BOXES = ["20", "40", "40HC", "45HC", "20RF", "40RF", "20OT", "40OT", "20FR", "40FR"];

/** "1,850.50" and "1850.5" are the same. Anything else is not a number. */
export const toAmount = (text: string) => { const clean = text.replace(/[,\s]/g, ""); return /^\d+(\.\d+)?$/.test(clean) && Number(clean) > 0 ? Number(clean) : null; };
const shown = (n: number | null | undefined) => (n == null ? "" : String(n));

/** What a row sends when a person says it is right as it stands. Null when something is still missing. */
export function asRead(row: Lane): RowIn | null {
  const charges = row.charges.map((c) => ({ label: c.label, amount: c.amount ?? 0, per: c.per }));
  if (!row.origin || !row.destination || (row.unit === "container" && !row.equipment) || charges.some((c) => !c.amount) || !(charges.length || row.breaks.length)) return null;
  return {
    general: false, index: row.index, tab: row.tab, row: row.row, origin: row.origin, destination: row.destination, mode: row.mode, equipment: row.equipment,
    currency: row.currency, charges, breaks: row.breaks.map((b) => ({ from_kg: b.from, amount: b.amount })), minimum: row.minimum ?? null,
  };
}

interface Props { sheet: Sheet; lane?: Lane; charge?: General; general?: boolean; pending: boolean; onSave: (body: RowIn) => void; onClose: () => void }

export function RowDialog({ sheet, lane, charge, general = Boolean(charge), pending, onSave, onClose }: Props) {
  const old = lane ?? charge;
  const [ends, setEnds] = useState({ origin: lane?.origin ?? "", destination: lane?.destination ?? "" });
  const [box, setBox] = useState(lane?.equipment ?? (lane ? "" : "40HC"));
  const [currency, setCurrency] = useState(old?.currency ?? sheet.rows.find((r) => r.currency)?.currency ?? "USD");
  const [lines, setLines] = useState(old?.charges.length ? old.charges.map((c) => ({ label: c.label, amount: shown(c.amount), per: c.per })) : lane?.breaks.length ? [] : [{ label: general ? "" : "Freight", amount: "", per: (general ? "shipment" : "container") as Per }]);
  const [breaks, setBreaks] = useState((lane?.breaks ?? []).map((b) => ({ from: b.from, amount: shown(b.amount) })));
  const [minimum, setMinimum] = useState(shown(lane?.minimum));
  const [tried, setTried] = useState(false);
  const change = (i: number, patch: Partial<(typeof lines)[number]>) => setLines((all) => all.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  const perBox = !breaks.length && (lines.find((l) => l.label === "Freight") ?? lines[0])?.per === "container";
  const bad = {
    origin: !general && !ends.origin.trim(), destination: !general && !ends.destination.trim(), box: !general && perBox && !box,
    lines: lines.some((l) => !l.label.trim() || toAmount(l.amount) == null), breaks: breaks.some((b) => toAmount(b.amount) == null),
  };
  const submit = (e: FormEvent) => {
    e.preventDefault(); setTried(true);
    if (Object.values(bad).some(Boolean)) return;
    onSave({
      general, index: old?.index ?? null, tab: old?.tab ?? null, row: old?.row ?? null, currency,
      charges: lines.map((l) => ({ label: l.label.trim(), amount: toAmount(l.amount)!, per: l.per })),
      breaks: breaks.map((b) => ({ from_kg: b.from, amount: toAmount(b.amount)! })), minimum: toAmount(minimum),
      ...(!general && { origin: ends.origin.trim(), destination: ends.destination.trim(), mode: lane?.mode ?? null, equipment: perBox ? box : null }),
    });
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={old ? (general ? "Change the charge" : "Change the rate") : general ? "Add a charge for every lane" : "Add a rate"}
      description={old?.check ? `${old.check}. Compare it with the file.` : old ? "Compare it with the file." : "For a price that is on the file but not in the list."}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button type="submit" form="rate-row" variant="primary" loading={pending}>Save</Button></>}>
      <form id="rate-row" noValidate onSubmit={submit} className="space-y-4">
        {sheet.file && <FileChip file={sheet.file} />}
        {!general && (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="From" error={tried && bad.origin ? "Which port or city?" : undefined}><Input value={ends.origin} maxLength={120} onChange={(e) => setEnds({ ...ends, origin: e.target.value })} /></Field>
            <Field label="To" error={tried && bad.destination ? "Which port or city?" : undefined}><Input value={ends.destination} maxLength={120} onChange={(e) => setEnds({ ...ends, destination: e.target.value })} /></Field>
          </div>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          {!general && perBox && <Field label="Container" error={tried && bad.box ? "Choose one" : undefined}><Select value={box} onChange={(e) => setBox(e.target.value)}><option value="">Choose one</option>{[...new Set([...(box ? [box] : []), ...BOXES])].map((b) => <option key={b}>{b}</option>)}</Select></Field>}
          <Field label="Currency"><Select value={currency} onChange={(e) => setCurrency(e.target.value)}>{[...new Set([currency, ...CURRENCIES])].map((c) => <option key={c}>{c}</option>)}</Select></Field>
        </div>
        {breaks.length > 0 && (
          <fieldset>
            <legend className="mb-1.5 text-sm font-medium">Price per kg</legend>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {breaks.map((b, i) => <Field key={b.from} label={b.from ? `${b.from} kg+` : "Under 45 kg"}><Input inputMode="decimal" className="num" aria-invalid={tried && toAmount(b.amount) == null ? true : undefined} value={b.amount} onChange={(e) => setBreaks((all) => all.map((x, j) => (j === i ? { ...x, amount: e.target.value } : x)))} /></Field>)}
              <Field label="Minimum" optional><Input inputMode="decimal" className="num" value={minimum} onChange={(e) => setMinimum(e.target.value)} /></Field>
            </div>
          </fieldset>
        )}
        <fieldset>
          <legend className="mb-1.5 text-sm font-medium">{general ? "The charge" : breaks.length ? "Surcharges" : "Price and surcharges"}</legend>
          <ul className="space-y-2">
            {lines.map((l, i) => (
              <li key={i} className="flex flex-wrap items-center gap-2 sm:flex-nowrap">
                <Input aria-label={`Name ${i + 1}`} className="min-w-0 basis-full sm:flex-1 sm:basis-0" value={l.label} maxLength={200} onChange={(e) => change(i, { label: e.target.value })} />
                <Input aria-label={`Amount ${i + 1}`} inputMode="decimal" className="num w-28" aria-invalid={tried && toAmount(l.amount) == null ? true : undefined} value={l.amount} onChange={(e) => change(i, { amount: e.target.value })} />
                <Select aria-label={`Counted ${i + 1}`} className="w-40" value={l.per} onChange={(e) => change(i, { per: e.target.value as Per })}>{PER.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</Select>
                {!general && (lines.length > 1 || breaks.length > 0) && <IconButton label={`Remove ${l.label || "this line"}`} className="text-muted" onClick={() => setLines((all) => all.filter((_, j) => j !== i))}><X /></IconButton>}
              </li>
            ))}
          </ul>
          {tried && bad.lines && <p role="alert" className="mt-1.5 text-sm text-over">Every line needs a name and an amount</p>}
          {!general && <Button size="sm" className="mt-3" icon={<Plus className="size-3.5" />} onClick={() => setLines((all) => [...all, { label: "", amount: "", per: "container" }])}>Add a surcharge</Button>}
        </fieldset>
      </form>
    </Dialog>
  );
}
