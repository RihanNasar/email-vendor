/** Filters and sorting that live in the URL, shared by the vendor and customer lists. */
import type { ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { ArrowDown, ArrowUp, ChevronsUpDown } from "lucide-react";
import { cn } from "@/lib/cn";

export function useUrlFilters() {
  const [params, setParams] = useSearchParams();
  const set = (patch: Record<string, string | null | undefined>) =>
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      for (const [key, value] of Object.entries(patch)) if (value) next.set(key, value); else next.delete(key);
      return next;
    }, { replace: true });
  return [params, set] as const;
}

export interface Sort { key: string; desc: boolean }

/** "score" or "-score" */
export const parseSort = (value: string | null, fallback: string): Sort => {
  const text = value || fallback;
  return { key: text.replace(/^-/, ""), desc: text.startsWith("-") };
};
export const sortParam = (sort: Sort) => `${sort.desc ? "-" : ""}${sort.key}`;

/** Unknown values always go last, whichever way the column is sorted. */
export function sortRows<T>(rows: T[], sort: Sort, by: Record<string, (row: T) => string | number | null | undefined>): T[] {
  const value = by[sort.key];
  if (!value) return rows;
  return [...rows].sort((a, b) => {
    const [x, y] = [value(a), value(b)];
    if (x == null || y == null) return (x == null ? 1 : 0) - (y == null ? 1 : 0);
    const order = typeof x === "string" ? x.localeCompare(String(y)) : x - Number(y);
    return sort.desc ? -order : order;
  });
}

export function SortHeader({ id, sort, onSort, children, descFirst, right, className }: { id: string; sort: Sort; onSort: (sort: Sort) => void; children: ReactNode; descFirst?: boolean; right?: boolean; className?: string }) {
  const active = sort.key === id;
  const Icon = !active ? ChevronsUpDown : sort.desc ? ArrowDown : ArrowUp;
  return (
    <th scope="col" aria-sort={active ? (sort.desc ? "descending" : "ascending") : "none"} className={cn(right && "!text-right", className)}>
      <button type="button" onClick={() => onSort({ key: id, desc: active ? !sort.desc : Boolean(descFirst) })}
        className={cn("group -mx-1.5 inline-flex h-7 items-center gap-1 rounded-sm px-1.5 hover:text-ink", right && "flex-row-reverse", active && "text-ink")}>
        {children}<Icon className={cn("size-3.5", !active && "opacity-0 group-hover:opacity-60 group-focus-visible:opacity-60")} aria-hidden />
      </button>
    </th>
  );
}
