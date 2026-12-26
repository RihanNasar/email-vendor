/** The website's head. On anything narrow the menu button is a stack of three containers: a hook takes one away, the other two
    fall across each other, and the menu comes down on cables, box by box. */
import { useEffect, useState, type ReactNode } from "react";
import { ChevronDown } from "lucide-react";
import { Logo } from "@/app/shell";
import { cn } from "@/lib/cn";
import { Popover } from "@/ui";
import { PROBLEMS, sendFor } from "./quay";

export interface Place { id: string; label: string; short?: string }

export function Head({ places, phone, children }: { places: Place[]; phone?: ReactNode; children: ReactNode }) {
  const [open, setOpen] = useState(false), [helps, setHelps] = useState(false);
  useEffect(() => {
    if (!open) return;
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); document.getElementById("stack-button")?.focus(); } };
    const wide = window.matchMedia("(min-width: 1280px)"), off = () => setOpen(false), main = document.getElementById("main");
    document.documentElement.style.overflow = "hidden"; if (main) main.inert = true; window.addEventListener("keydown", key); wide.addEventListener("change", off);
    return () => { document.documentElement.style.overflow = ""; if (main) main.inert = false; window.removeEventListener("keydown", key); wide.removeEventListener("change", off); };
  }, [open]);
  return (
    <header className="sticky top-0 z-40 border-b border-line/70 bg-ground/95">
      <div className="mx-auto flex h-[72px] w-full max-w-[1320px] items-center gap-2 px-5 md:px-10 xl:gap-4">
        <a href="#top" className="mr-2 rounded-sm" aria-label="Purser, to the top"><Logo /></a>
        <nav aria-label="Page" className="mr-auto hidden items-center whitespace-nowrap text-muted xl:flex">
          <Popover open={helps} onOpenChange={setHelps} className="w-[560px] p-3" trigger={<button type="button" className="flex h-10 items-center gap-1.5 rounded-sm px-2.5 hover:text-ink">How it helps<ChevronDown className="size-3.5" aria-hidden /></button>}>
            <ul className="grid grid-cols-2 gap-1">
              {PROBLEMS.map((p, i) => <li key={p.box}><button type="button" onClick={() => { setHelps(false); sendFor(i); }} className="w-full rounded px-3.5 py-2.5 text-left transition-colors hover:bg-sunken"><span className="block font-medium text-ink">{p.box}</span><span className="block text-sm text-muted">{p.answer}</span></button></li>)}
            </ul>
          </Popover>
          {places.map((p) => <a key={p.id} href={`#${p.id}`} className="flex h-10 items-center rounded-sm px-2.5 hover:text-ink">{p.label}</a>)}
        </nav>
        <div className="flex items-center gap-1 max-xl:ml-auto">{children}</div>
        <button id="stack-button" type="button" aria-expanded={open} aria-controls="stack-menu" aria-label={open ? "Close the menu" : "Open the menu"} onClick={() => setOpen(!open)} className={cn("stack-button xl:hidden", open && "is-open")}>
          <i /><i /><i />
        </button>
      </div>
      <div id="stack-menu" inert={!open} className={cn("stack-menu xl:hidden", open && "is-open")}>
        <nav aria-label="Menu" className="mx-auto flex min-h-full w-full max-w-[520px] flex-col px-5 pb-8 pt-7">
          <ul className="grid gap-2">
            {[{ id: "help", label: "How it helps", short: "Pick a box" }, ...places].map((p, i, all) => (
              // The lowest box lands first, as on any ship.
              <li key={p.id} className="stack-item" style={{ "--i": all.length - 1 - i } as React.CSSProperties}>
                <a href={`#${p.id}`} onClick={() => setOpen(false)} className="clay-box flex h-[60px] items-center justify-between gap-4 rounded-[3px] px-5"><span className="font-head text-[21px]">{p.label}</span><span className="text-sm text-muted">{p.short}</span></a>
              </li>
            ))}
          </ul>
          {phone && <div className="stack-item mt-auto pt-8" style={{ "--i": places.length + 2 } as React.CSSProperties}>{phone}</div>}
        </nav>
      </div>
    </header>
  );
}
