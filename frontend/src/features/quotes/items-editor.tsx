import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import type { S } from "@/api/client";
import { Button, IconButton, Input } from "@/ui";

type Item = S["SupplyItem"];
export const emptyItem: Item = { description: "", quantity: 1, unit: "pcs", sku: null };
export const cleanItems = (items: Item[]) => items.filter((i) => i.description.trim()).map((i) => ({ ...i, description: i.description.trim(), unit: i.unit.trim() || "pcs", sku: i.sku?.trim() || null }));

/** Goods to price: description, article number, quantity and unit. */
export function ItemsEditor({ items, onChange }: { items: Item[]; onChange: (items: Item[]) => void }) {
  // Kept as typed, so "1." and an empty box do not jump while someone is still writing.
  const [typing, setTyping] = useState<{ index: number; text: string } | null>(null);
  const set = (index: number, patch: Partial<Item>) => onChange(items.map((it, i) => (i === index ? { ...it, ...patch } : it)));
  return (
    <div>
      <ul className="space-y-3 sm:space-y-2">
        {items.map((item, i) => (
          <li key={i} className="grid grid-cols-[1fr_1fr_1fr_auto] gap-2 sm:grid-cols-[minmax(0,1fr)_112px_84px_76px_auto]">
            <Input className="col-span-4 sm:col-span-1" value={item.description} placeholder="What is it?" aria-label={`Item ${i + 1}`} onChange={(e) => set(i, { description: e.target.value })} />
            <Input value={item.sku ?? ""} placeholder="Part no." aria-label={`Part number for item ${i + 1}`} onChange={(e) => set(i, { sku: e.target.value })} />
            <Input className="num text-right" inputMode="decimal" aria-label={`Quantity for item ${i + 1}`} value={typing?.index === i ? typing.text : String(item.quantity)}
              onChange={(e) => {
                const text = e.target.value.replace(/[^\d.]/g, "");
                setTyping({ index: i, text });
                if (Number(text) > 0) set(i, { quantity: Number(text) });
              }} onBlur={() => setTyping(null)} />
            <Input value={item.unit} placeholder="Unit" aria-label={`Unit for item ${i + 1}`} onChange={(e) => set(i, { unit: e.target.value })} />
            <IconButton label="Remove this item" disabled={items.length === 1} onClick={() => { setTyping(null); onChange(items.filter((_, j) => j !== i)); }}><Trash2 /></IconButton>
          </li>
        ))}
      </ul>
      <Button size="sm" variant="ghost" className="mt-2" icon={<Plus className="size-4" />} onClick={() => onChange([...items, emptyItem])}>Add an item</Button>
    </div>
  );
}
