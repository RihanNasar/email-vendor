import { useState } from "react";
import { Check, X } from "lucide-react";
import { Button, IconButton } from "@/ui";
import { AssignPicker, LabelPicker, SnoozePicker } from "./thread-actions";
import type { Pop } from "./conversation-header";
import type { Patch } from "./use-inbox";

/** Takes the place of the view tabs while conversations are selected. */
export function BulkBar({ count, all, onAll, onClear, onPatch }: { count: number; all: number; onAll: () => void; onClear: () => void; onPatch: (patch: Patch, said: string) => void }) {
  const [pop, setPop] = useState<Pop>(null);
  const popProps = (name: Pop) => ({ open: pop === name, onOpenChange: (open: boolean) => setPop(open ? name : null) });
  return (
    <div role="toolbar" aria-label="Selected conversations" className="border-t border-line bg-action-soft px-2.5 pb-2 pt-1">
      <div className="flex h-8 items-center gap-1 text-sm">
        <span className="num pl-1 font-semibold" role="status">{count} selected</span>
        {count < all && <button type="button" onClick={onAll} className="ml-1.5 rounded-sm font-medium text-action hover:underline">Select all {all} shown</button>}
        <IconButton label="Clear selection" shortcut="Esc" size="sm" className="ml-auto" onClick={onClear}><X /></IconButton>
      </div>
      <div className="flex flex-wrap gap-1.5">
        <Button size="sm" icon={<Check className="size-4" />} onClick={() => onPatch({ state: "done" }, "Marked done")}>Done</Button>
        <SnoozePicker text {...popProps("snooze")} onPick={onPatch} />
        <AssignPicker text {...popProps("assign")} onPick={onPatch} />
        <LabelPicker {...popProps("label")} onPick={onPatch} />
      </div>
    </div>
  );
}
