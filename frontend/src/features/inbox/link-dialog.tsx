import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { FileText, Ship } from "lucide-react";
import { call, client } from "@/api/client";
import { useDebounced } from "@/lib/use-debounced";
import { Dialog, SearchBox } from "@/ui";
import type { Patch } from "./use-inbox";

/** Ties a conversation to a quote or shipment that already exists. */
export function LinkDialog({ open, onOpenChange, onPick }: { open: boolean; onOpenChange: (open: boolean) => void; onPick: (patch: Patch, said: string) => void }) {
  const [text, setText] = useState("");
  const q = useDebounced(text.trim(), 200);
  const hits = useQuery({ queryKey: ["search", q, "link"], enabled: open && q.length >= 2, queryFn: () => call(client.GET("/api/v1/search", { params: { query: { q, limit: 30 } } })) });
  const found = (hits.data ?? []).filter((h) => h.type === "quote" || h.type === "shipment");
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Link to a quote or shipment" size="md">
      <SearchBox value={text} onChange={setText} placeholder="Reference, company, container or place" />
      <ul className="mt-3 min-h-40">
        {q.length >= 2 && found.map((h) => (
          <li key={h.type + h.id}>
            <button type="button" className="flex min-h-11 w-full items-center gap-3 rounded-sm px-2 py-1.5 text-left hover:bg-action-soft"
              onClick={() => { onOpenChange(false); onPick(h.type === "quote" ? { quote_id: h.id } : { shipment_id: h.id }, "Linked"); }}>
              {h.type === "quote" ? <FileText className="size-4 shrink-0 text-muted" aria-label="Quote" /> : <Ship className="size-4 shrink-0 text-muted" aria-label="Shipment" />}
              <span className="min-w-0 flex-1"><span className="block truncate font-medium">{h.title}</span><span className="block truncate text-sm text-muted">{h.detail}</span></span>
            </button>
          </li>
        ))}
        {q.length >= 2 && hits.isSuccess && !found.length && <li className="px-2 py-3 text-muted">No quote or shipment matches "{q}".</li>}
        {q.length < 2 && <li className="px-2 py-3 text-sm text-muted">Type at least two letters or digits.</li>}
      </ul>
    </Dialog>
  );
}
