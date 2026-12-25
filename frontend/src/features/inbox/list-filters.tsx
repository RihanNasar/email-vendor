import { ChevronDown, SlidersHorizontal } from "lucide-react";
import type { S } from "@/api/client";
import { useLabels } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { fmtNumber } from "@/lib/format";
import { CATEGORY } from "@/lib/labels";
import { Button, Field, Menu, MenuItem, Popover, Select } from "@/ui";
import { useCounts, VIEWS, type useFilters, type View } from "./use-inbox";

type Props = Pick<ReturnType<typeof useFilters>, "filters" | "set">;

const TABS: View[] = ["needs_reply", "open", "waiting"];
const countOf = (counts: S["ThreadCounts"] | undefined, view: View) => (counts && view in counts ? counts[view as "open"] : undefined);

/** Three views in sight, the rest one click away. The last tab takes the name of whichever of those is showing. */
export function Views({ filters, set }: Props) {
  const counts = useCounts();
  const more = VIEWS.filter((v) => !TABS.includes(v.value));
  const other = more.find((v) => v.value === filters.view);
  const tab = (on: boolean) => cn("relative flex h-10 shrink-0 items-center gap-1.5 px-2 text-sm font-medium transition-colors after:absolute after:inset-x-2 after:bottom-0 after:h-[3px] focus-visible:ring-inset focus-visible:ring-offset-0", on ? "text-ink after:bg-action" : "text-muted hover:text-ink");
  const pick = (view: View) => set({ view: view === "needs_reply" ? undefined : view });
  return (
    <div className="flex px-2" role="group" aria-label="View">
      {TABS.map((v) => (
        <button key={v} type="button" aria-pressed={filters.view === v} onClick={() => pick(v)} className={tab(filters.view === v)}>
          {VIEWS.find((x) => x.value === v)!.label}
          <span className="num font-normal opacity-80">{fmtNumber(countOf(counts, v))}</span>
        </button>
      ))}
      <Menu trigger={
        <button type="button" aria-label={other ? `View: ${other.label}. Change view` : "More views"} className={cn(tab(Boolean(other)), "ml-auto")}>
          {other?.label ?? "More"}
          <ChevronDown className="size-3.5" aria-hidden />
        </button>
      }>
        {more.map((v) => (
          <MenuItem key={v.value} checked={filters.view === v.value} onSelect={() => pick(v.value)}>
            <span className="flex justify-between gap-6">{v.label}<span className="num text-muted">{fmtNumber(countOf(counts, v.value))}</span></span>
          </MenuItem>
        ))}
      </Menu>
    </div>
  );
}

export function FilterButton({ filters, set }: Props) {
  const labels = useLabels().data ?? [];
  const byCategory = useCounts()?.by_category;
  const active = [filters.category, filters.label_id].filter(Boolean).length;
  return (
    <Popover align="end" className="w-64 space-y-3" trigger={
      <Button className={cn("px-2.5", active > 0 && "border-action text-action")} aria-label={active ? `Filters, ${active} on` : "Filters"} icon={<SlidersHorizontal className="size-4" />}>
        {active > 0 && <span className="num">{active}</span>}
      </Button>
    }>
      <Field label="About">
        <Select value={filters.category ?? ""} onChange={(e) => set({ category: e.target.value })}>
          <option value="">Anything</option>
          {Object.entries(CATEGORY).filter(([k]) => k !== "spam").map(([k, label]) => <option key={k} value={k}>{label}{byCategory?.[k] ? ` (${byCategory[k]})` : ""}</option>)}
        </Select>
      </Field>
      <Field label="Label">
        <Select value={filters.label_id ?? ""} onChange={(e) => set({ label: e.target.value })}>
          <option value="">Any label</option>
          {labels.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
        </Select>
      </Field>
      {active > 0 && <Button size="sm" variant="ghost" onClick={() => set({ category: undefined, label: undefined })}>Clear filters</Button>}
    </Popover>
  );
}
