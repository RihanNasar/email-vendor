/** A carrier's rate sheet as we understood it. Nothing here is used until a person says it is right. */
import { useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Table2 } from "lucide-react";
import { ApiError, call, client, type S } from "@/api/client";
import { keys, useAction, useCan } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { fmtDate, fmtMoney, plural } from "@/lib/format";
import { MODE } from "@/lib/labels";
import { Button, buttonClass, Empty, ErrorState, Field, FileChip, Fold, Input, PageBody, PageHeader, SearchBox, Skeleton } from "@/ui";
import { rowText } from "./link";
import { SheetState } from "./vendor-sheets";

type Sheet = S["RateSheetOut"];
type Lane = Sheet["rows"][number];
const MOST = 100;
const PER = { container: "a container", kg: "a kg", cbm: "a cbm", shipment: "a shipment" } as const;

export function RatesPage({ id: given }: { id?: number }) {
  const param = Number(useParams().id);
  const id = given ?? param;
  const query = useQuery({ queryKey: [...keys.rates, id], queryFn: () => call(client.GET("/api/v1/rate-sheets/{sheet_id}", { params: { path: { sheet_id: id } } })), enabled: Number.isInteger(id) });
  if (query.isPending && Number.isInteger(id)) return <PageBody className="pt-16"><Skeleton className="h-11 w-96 max-w-full" /><Skeleton className="mt-10 h-60 rounded-lg" /></PageBody>;
  if (!query.data) return query.error instanceof ApiError && query.error.status !== 404 ? <ErrorState error={query.error} retry={() => void query.refetch()} /> : <Empty icon={<Table2 />} title="No such rate sheet" action={<Link to="/vendors" className={buttonClass()}>All vendors</Link>} />;
  return <Loaded key={id} sheet={query.data} />;
}

function Loaded({ sheet }: { sheet: Sheet }) {
  // Somebody followed a figure here: its row comes first.
  const pointed = useSearchParams()[0].has("row");
  return (
    <>
      <PageHeader title={`Rates from ${sheet.partner.company}`} meta={<><SheetState sheet={sheet} /><span>{plural(sheet.lane_count, "rate")}</span><Link to={`/vendors/${sheet.partner.id}`} className="link">About this vendor</Link></>} />
      <PageBody>
        {pointed ? <><Lanes sheet={sheet} /><div className="h-10" /><Decide sheet={sheet} /></> : <><Decide sheet={sheet} /><Lanes sheet={sheet} /></>}
        <div className="mt-10 border-t border-line">
          {sheet.skipped.length > 0 && (
            <Fold title="Not understood, so not used" note={sheet.skipped.length}>
              <ul className="space-y-2">{sheet.skipped.map((x, i) => <li key={i} className="flex gap-4"><span className="num w-40 shrink-0 truncate text-muted">{rowText(x.tab, x.row)}</span><span className="min-w-0 break-words">{x.why}</span></li>)}</ul>
            </Fold>
          )}
          {sheet.general.length > 0 && (
            <Fold title="Charges for every lane" note={sheet.general.length}>
              <p className="mb-3 text-muted">Allowed on their bills up to these amounts. Not added to your quotes by themselves, but each quote mentions them.</p>
              <ul className="divide-y divide-line">{sheet.general.flatMap((g) => g.charges.map((c) => <li key={g.tab + c.cell} className="flex justify-between gap-4 py-2.5"><span>{c.label}</span><span className="num shrink-0">{fmtMoney(c.amount, g.currency ?? "")} {PER[c.per]}</span></li>))}</ul>
            </Fold>
          )}
          {sheet.notes.length > 0 && <Fold title="Small print" note={sheet.notes.length}><ul className="space-y-2">{sheet.notes.map((n) => <li key={n} className="break-words">{n}</li>)}</ul></Fold>}
        </div>
      </PageBody>
    </>
  );
}

function Decide({ sheet }: { sheet: Sheet }) {
  const canEdit = useCan("contacts");
  const [from, setFrom] = useState(sheet.valid_from ?? "");
  const [until, setUntil] = useState(sheet.valid_until ?? "");
  const save = useAction({
    run: (body: S["RateSheetPatch"]) => call(client.PATCH("/api/v1/rate-sheets/{sheet_id}", { params: { path: { sheet_id: sheet.id } }, body })),
    refresh: [keys.rates, keys.desk, keys.invoices, keys.partners],
    success: (_, body) => (body.status === "active" ? "In use. Open bills from this vendor were checked against it." : body.status === "retired" ? "No longer used" : "Dates saved"),
  });
  const draft = sheet.status === "draft", active = sheet.status === "active";
  const dates = { valid_from: from || null, valid_until: until || null };
  const moved = from !== (sheet.valid_from ?? "") || until !== (sheet.valid_until ?? "");
  return (
    <section className="relief mb-10 px-5 py-6 md:px-8" aria-label="Use these rates">
      <h2 className="text-xl">{draft ? "Compare a few rows with the file, then use them" : active ? "Used for new quotes and to check their bills" : "Kept, but not used"}</h2>
      <p className="mt-1.5 max-w-prose text-muted">{draft ? "The file was read by rules, not by AI. Every price below shows where it stands in the file." : active ? "A bill is checked against the sheet that held on the day the cargo left." : "Bills are no longer checked against it."}</p>
      <div className="mt-6 flex flex-wrap items-end gap-4">
        <Field label="Valid from" className="w-40"><Input type="date" value={from} disabled={!canEdit} onChange={(e) => setFrom(e.target.value)} /></Field>
        <Field label="Until" className="w-40"><Input type="date" value={until} disabled={!canEdit} onChange={(e) => setUntil(e.target.value)} /></Field>
        {canEdit && <>
          {active && moved && <Button loading={save.isPending} onClick={() => save.mutate(dates)}>Save dates</Button>}
          {!active && <Button variant={draft ? "primary" : "secondary"} loading={save.isPending} onClick={() => save.mutate({ ...dates, status: "active" })}>Use these rates</Button>}
          {(active || draft) && <Button variant="ghost" disabled={save.isPending} onClick={() => save.mutate({ status: "retired" })}>{draft ? "Do not use" : "Stop using them"}</Button>}
        </>}
        {sheet.file && <span className="sm:ml-auto"><FileChip file={sheet.file} /></span>}
      </div>
      {active && sheet.activated_by && <p className="mt-4 text-sm text-muted">Approved by {sheet.activated_by}, {fmtDate(sheet.activated_at)}</p>}
    </section>
  );
}

function Lanes({ sheet }: { sheet: Sheet }) {
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState("");
  const row = Number(params.get("row")) || null, tab = params.get("tab");
  const pointed = row != null && sheet.rows.some((r) => r.row === row && r.tab === tab);
  const extra = row != null && !pointed ? sheet.general.find((g) => g.row === row && g.tab === tab) : undefined;
  const shown = useMemo(() => {
    if (pointed) return sheet.rows.filter((r) => r.row === row && r.tab === tab);
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    return sheet.rows.filter((r) => { const text = `${r.origin} ${r.destination} ${r.equipment ?? ""} ${r.tab}`.toLowerCase(); return words.every((w) => text.includes(w)); });
  }, [sheet.rows, q, row, tab, pointed]);
  const all = () => setParams((now) => { const p = new URLSearchParams(now); p.delete("row"); p.delete("tab"); return p; }, { replace: true });
  return (
    <section aria-label="Rates">
      {extra && <div className="mb-6 rounded-md bg-panel px-5 py-4" role="status"><p className="text-sm text-muted">{rowText(extra.tab, extra.row)}</p>{extra.charges.map((c) => <p key={c.cell} className="text-md">{c.label}: <span className="num font-medium">{fmtMoney(c.amount, extra.currency ?? "")}</span> {PER[c.per]}</p>)}</div>}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        {pointed ? <p>{rowText(tab ?? "", row)}. <button type="button" className="link" onClick={all}>Show every rate</button></p> : <SearchBox value={q} onChange={setQ} placeholder="Search by port or container" className="w-full sm:w-72" />}
      </div>
      <ul className="divide-y divide-line border-t border-line">
        {shown.slice(0, MOST).map((r) => <LaneRow key={`${r.tab}${r.row}${r.origin}${r.destination}${r.equipment}${r.charges[0]?.cell ?? ""}`} lane={r} open={pointed} />)}
      </ul>
      {!shown.length && <p className="py-10 text-center text-muted">No rate matches that.</p>}
      {shown.length > MOST && <p className="mt-4 text-sm text-muted">The first {MOST} of {shown.length}. Search to see the others.</p>}
    </section>
  );
}

function LaneRow({ lane: r, open }: { lane: Lane; open: boolean }) {
  const money = (n: number) => fmtMoney(n, r.currency ?? "");
  const extras = r.charges.filter((c) => c.label !== "Freight");
  const freight = r.charges.find((c) => c.label === "Freight");
  const facts = [r.transit_days != null && `${r.transit_days} days`, r.free_days != null && `${r.free_days} free days`, r.valid_until && `until ${fmtDate(r.valid_until)}`, r.carrier].filter(Boolean).join(", ");
  return (
    <li className={cn("grid gap-x-8 gap-y-1 py-4 md:grid-cols-[minmax(0,1.1fr)_minmax(0,1.4fr)_auto]", open && "rounded-md bg-panel px-5")}>
      <div className="min-w-0"><p className="font-medium">{r.origin} to {r.destination}</p><p className="text-sm text-muted">{[r.equipment ? `${r.equipment}${/\d$/.test(r.equipment) ? "ft" : ""}` : (r.mode ? MODE[r.mode] : null), facts].filter(Boolean).join(", ")}</p></div>
      <div className="num min-w-0">
        {freight && <p>{money(freight.amount)} {PER[freight.per]}</p>}
        {r.breaks.length > 0 && <p>{r.breaks.map((b) => `${b.from ? `${b.from} kg+` : "Under 45 kg"} ${b.amount}`).join(", ")}{r.minimum ? `, minimum ${money(r.minimum)}` : ""}</p>}
        {extras.length > 0 && <p className="text-sm text-muted">Plus {extras.map((c) => `${c.label} ${money(c.amount)}${c.per === r.unit ? "" : ` ${PER[c.per]}`}`).join(", ")}</p>}
        {r.remarks && <p className="text-sm text-flag-text">{r.remarks}</p>}
      </div>
      <p className="num text-sm text-muted md:text-right">{rowText(r.tab, r.row)}</p>
    </li>
  );
}
