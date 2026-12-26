import { useState } from "react";
import type { S } from "@/api/client";
import { fmtMoney } from "@/lib/format";
import { Button, Confirm } from "@/ui";
import { rowText } from "./link";
import { asRead, type RowIn } from "./row-dialog";

type Sheet = S["RateSheetOut"];
type Lane = Sheet["rows"][number];
type General = Sheet["general"][number];

export const openRows = (sheet: Sheet) => ({ lanes: sheet.rows.filter((r) => r.check && !r.out), charges: sheet.general.filter((g) => g.check && !g.out) });

/** Rows we could read only in part. They are not used until a person confirms them, and never dropped without a word. */
export function ToCheck({ sheet, busy, onSave, onChange, onAll, allBusy }: { sheet: Sheet; onAll: (indexes: number[]) => void; allBusy: boolean; busy: number | null; onSave: (body: RowIn) => void; onChange: (row: { lane?: Lane; charge?: General }) => void }) {
  const { lanes, charges } = openRows(sheet);
  const [sure, setSure] = useState(false);
  if (!lanes.length && !charges.length) return null;
  const complete = lanes.filter((r) => asRead(r));
  const price = (r: Lane | General) => ("breaks" in r && r.breaks.length ? r.breaks.map((b) => b.amount).join(" / ") : r.charges[0]?.amount == null ? "price missing" : fmtMoney(r.charges[0].amount, r.currency ?? ""));
  return (
    <section aria-label="Rows to check" className="mb-10 rounded-lg bg-flag-soft px-5 py-6 md:px-8">
      <h2 className="text-xl">{lanes.length + charges.length === 1 ? "One row needs your eye" : `${lanes.length + charges.length} rows need your eye`}</h2>
      <p className="mt-1.5 max-w-prose">We read them, but not with certainty. Compare each with the file. Until then they are not used.</p>
      {complete.length > 3 && <Button size="sm" className="mt-4" loading={allBusy} onClick={() => setSure(true)}>I compared them, all {complete.length} are right</Button>}
      <ul className="mt-4 divide-y divide-line border-t border-line">
        {lanes.map((r) => {
          const ready = asRead(r);
          return (
            <Row key={`l${r.index}`} title={`${r.origin || "?"} to ${r.destination || "?"}${r.equipment ? `, ${r.equipment}` : ""}: ${price(r)}`} why={r.check!} where={rowText(r.tab, r.row)} busy={busy === r.index}
              onRight={ready ? () => onSave(ready) : undefined} onChange={() => onChange({ lane: r })} onOut={() => onSave({ general: false, index: r.index, tab: r.tab, row: r.row, out: true, charges: [], breaks: [] })} />
          );
        })}
        {charges.map((g) => (
          <Row key={`g${g.index}`} title={`${g.charges[0]?.label ?? "Charge"}: ${price(g)}`} why={g.check!} where={rowText(g.tab, g.row)} busy={false}
            onRight={g.charges[0]?.amount ? () => onSave({ general: true, index: g.index, tab: g.tab, row: g.row, currency: g.currency, charges: g.charges.map((c) => ({ label: c.label, amount: c.amount!, per: c.per })), breaks: [] }) : undefined}
            onChange={() => onChange({ charge: g })} onOut={() => onSave({ general: true, index: g.index, tab: g.tab, row: g.row, out: true, charges: [], breaks: [] })} />
        ))}
      </ul>
      <Confirm open={sure} onOpenChange={setSure} danger={false} title={`Use these ${complete.length} rates as they are?`} action="They are right" pending={allBusy} onConfirm={() => { onAll(complete.map((r) => r.index)); setSure(false); }}>
        Quotes will be priced from them, and vendor bills checked against them. A misread figure would go into both.
      </Confirm>
    </section>
  );
}

function Row({ title, why, where, busy, onRight, onChange, onOut }: { title: string; why: string; where: string; busy: boolean; onRight?: () => void; onChange: () => void; onOut: () => void }) {
  return (
    <li className="flex flex-wrap items-center gap-x-6 gap-y-3 py-4">
      <div className="min-w-0 flex-1 basis-64"><p className="break-words font-medium">{title}</p><p className="break-words text-sm">{why}. <span className="num text-muted">{where}</span></p></div>
      <div className="flex flex-wrap gap-2">
        {onRight && <Button size="sm" loading={busy} onClick={onRight}>It is right</Button>}
        <Button size="sm" onClick={onChange}>{onRight ? "Change" : "Fill in"}</Button>
        <Button size="sm" variant="ghost" onClick={onOut}>Leave out</Button>
      </div>
    </li>
  );
}
