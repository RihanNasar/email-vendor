import { AlertTriangle, Plus, Trash2 } from "lucide-react";
import { daysUntil, fmtDate } from "@/lib/format";
import { CURRENCIES } from "@/lib/labels";
import { Button, IconButton, Input, Select } from "@/ui";

export interface RateRow { code: string; value: string }

const read = (text: string) => Number(text.replace(",", "."));
const tidy = (n: number) => String(Number(n.toPrecision(5)));

export const fromRates = (rates: Record<string, number>): RateRow[] => Object.entries(rates).map(([code, value]) => ({ code, value: String(value) })).sort((a, b) => a.code.localeCompare(b.code));
export const toRates = (rows: RateRow[]): Record<string, number> => Object.fromEntries(rows.map((r) => [r.code, read(r.value)]));

/** One message per row, or undefined. */
export const rateErrors = (rows: RateRow[], base: string) =>
  rows.map((r, i) => (!r.code ? "Choose a currency" : r.code === base ? "This is your own currency" : rows.findIndex((x) => x.code === r.code) !== i ? `${r.code} is listed twice` : read(r.value) > 0 ? undefined : "Enter a rate above 0"));

/** The same rates seen from another currency. Without a rate for it there is nothing to work from. */
export function rebase(rows: RateRow[], from: string, to: string): RateRow[] {
  const pivot = read(rows.find((r) => r.code === to)?.value ?? "");
  if (!(pivot > 0)) return [...rows.filter((r) => r.code !== to).map((r) => ({ ...r, value: "" })), { code: from, value: "" }];
  return [...rows.filter((r) => r.code !== to).map((r) => ({ code: r.code, value: read(r.value) > 0 ? tidy(read(r.value) / pivot) : "" })), { code: from, value: tidy(1 / pivot) }].sort((a, b) => a.code.localeCompare(b.code));
}

const today = () => { const d = new Date(); return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 10); };

export function Rates({ base, rows, errors, checked, readOnly, onChange, onChecked }: { base: string; rows: RateRow[]; errors: (string | undefined)[]; checked: string | null; readOnly: boolean; onChange: (rows: RateRow[]) => void; onChecked: (day: string) => void }) {
  const age = checked ? -daysUntil(checked) : null;
  const set = (i: number, patch: Partial<RateRow>) => onChange(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  const unused = CURRENCIES.filter((c) => c !== base && !rows.some((r) => r.code === c));
  return (
    <div className="mt-3">
      {(age == null || age > 30) ? (
        <div className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-2 rounded bg-flag-soft px-3 py-2.5 text-flag-text">
          <AlertTriangle className="size-4 shrink-0" aria-hidden />
          <p className="min-w-0 flex-1 basis-56 text-sm">{age == null ? "Nobody has checked these rates yet. They are only starting values, so offers may be ranked wrongly." : `Last checked ${age} days ago. Rates move, so look them over.`}</p>
          {!readOnly && <Button size="sm" onClick={() => onChecked(today())}>I checked them today</Button>}
        </div>
      ) : <p className="mb-3 text-sm text-muted">Last checked {age === 0 ? "today" : fmtDate(checked)}</p>}
      <ul className="space-y-2">
        {rows.map((r, i) => (
          <li key={i}>
            <div className="flex items-center gap-2">
              <span className="num w-3 text-right text-muted">1</span>
              {CURRENCIES.includes(r.code) || !r.code ? (
                <Select className="w-24" aria-label={`Currency ${i + 1}`} value={r.code} onChange={(e) => set(i, { code: e.target.value })}>
                  {[r.code, ...unused].filter(Boolean).sort().map((c) => <option key={c}>{c}</option>)}
                </Select>
              ) : <span className="w-24 pl-2.5">{r.code}</span>}
              <span className="text-muted">=</span>
              <Input className="num w-28" inputMode="decimal" aria-label={`1 ${r.code} in ${base}`} aria-invalid={errors[i] ? true : undefined} aria-describedby={errors[i] ? `rate-error-${i}` : undefined} value={r.value} onChange={(e) => set(i, { value: e.target.value })} />
              <span>{base}</span>
              {!readOnly && <IconButton label={`Remove ${r.code}`} className="text-muted" onClick={() => onChange(rows.filter((_, j) => j !== i))}><Trash2 /></IconButton>}
            </div>
            {errors[i] && <p id={`rate-error-${i}`} className="ml-5 mt-1 text-sm text-over">{errors[i]}</p>}
          </li>
        ))}
      </ul>
      {!rows.length && <p className="text-sm text-muted">No other currencies. Offers in them cannot be compared.</p>}
      {!readOnly && unused.length > 0 && <Button size="sm" className="mt-3" icon={<Plus className="size-4" />} onClick={() => onChange([...rows, { code: unused[0], value: "" }])}>Add a currency</Button>}
    </div>
  );
}
