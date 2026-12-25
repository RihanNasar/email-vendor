import { Link } from "react-router-dom";
import type { S } from "@/api/client";

type Ref = S["RateRef"] | { [key: string]: unknown };
const at = (ref: Ref) => ref as { sheet_id: number; filename: string; tab: string; row: number; cell?: string | null; how?: string | null };

export const rateHref = (ref: Ref) => { const r = at(ref); return `/rates/${r.sheet_id}?${new URLSearchParams({ tab: r.tab, row: String(r.row) }).toString()}`; };
export const rateText = (ref: Ref) => { const r = at(ref); return `${r.filename}, tab ${r.tab}, ${r.cell ? `cell ${r.cell}` : `row ${r.row}`}${r.how ? `: ${r.how}` : ""}`; };

/** Straight to the row a figure came from. */
export function RateLink({ at: ref }: { at: Ref }) {
  const r = at(ref);
  return <Link to={rateHref(ref)} className="link break-words">{r.filename}, {r.tab}, {r.cell ? `cell ${r.cell}` : `row ${r.row}`}</Link>;
}
