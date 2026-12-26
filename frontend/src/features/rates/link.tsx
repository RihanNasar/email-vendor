import { Link } from "react-router-dom";
import type { S } from "@/api/client";

type Ref = S["RateRef"] | { [key: string]: unknown };
const at = (ref: Ref) => ref as { sheet_id: number; filename: string; tab: string; row: number; cell?: string | null; how?: string | null };

/** A spreadsheet has tabs, rows and cells. A PDF has pages, and lines on them. */
export const isPage = (tab: string) => /^(Page \d+|Added by hand)$/.test(tab);
export const rowText = (tab: string, row: number) => (tab === "Added by hand" ? tab : `${tab}, ${isPage(tab) ? "line" : "row"} ${row}`);
const spot = (r: ReturnType<typeof at>) => (r.cell ? (isPage(r.tab) ? r.cell : `cell ${r.cell}`) : isPage(r.tab) ? `line ${r.row}` : `row ${r.row}`);

export const rateHref = (ref: Ref) => { const r = at(ref); return `/rates/${r.sheet_id}?${new URLSearchParams({ tab: r.tab, row: String(r.row) }).toString()}`; };
export const rateText = (ref: Ref) => { const r = at(ref); return `${r.filename}, ${isPage(r.tab) ? r.tab.toLowerCase() : `tab ${r.tab}`}, ${spot(r)}${r.how ? `: ${r.how}` : ""}`; };

/** Straight to the row a figure came from. */
export function RateLink({ at: ref }: { at: Ref }) {
  const r = at(ref);
  return <Link to={rateHref(ref)} className="link break-words">{r.filename}, {r.tab}, {spot(r)}</Link>;
}
