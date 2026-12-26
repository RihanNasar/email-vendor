/** The website's head: a voyage along the page (sea-route.tsx). On anything narrow the menu button is a stack of three containers: a hook takes one away, the other two
    fall across each other, and the menu comes down on cables, box by box. */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { ChevronDown } from "lucide-react";
import { Logo } from "@/app/shell";
import { cn } from "@/lib/cn";
import { Popover } from "@/ui";
import { PROBLEMS, sendFor } from "./quay";
import { useVoyage, Water } from "./sea-route";

export interface Place { id: string; label: string; short?: string }

const HELP: Place = { id: "help", label: "How it helps", short: "Pick a box" };

export function Head({ places, phone, children }: { places: Place[]; phone?: ReactNode; children: ReactNode }) {
  const head = useRef<HTMLElement>(null);
  // In the order of the page, so the ship never has to turn round.
  const all = [...places.slice(0, 1), HELP, ...places.slice(1)], ports = [...all.map((p) => p.id), "talk"];
  const at = useVoyage(head, ports);
  const port = (i: number) => cn("port", i + 1 === at && "is-here", i + 1 < at && "is-past");
  const [open, setOpen] = useState(false), [helps, setHelps] = useState(false);
  useEffect(() => {
    if (!open) return;
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); document.getElementById("stack-button")?.focus(); } };
    const wide = window.matchMedia("(min-width: 1280px)"), off = () => setOpen(false), main = document.getElementById("main");
    document.documentElement.style.overflow = "hidden"; if (main) main.inert = true; window.addEventListener("keydown", key); wide.addEventListener("change", off);
    return () => { document.documentElement.style.overflow = ""; if (main) main.inert = false; window.removeEventListener("keydown", key); wide.removeEventListener("change", off); };
  }, [open]);
  return (
    <header ref={head} className="sticky top-0 z-40 border-b border-edge/40 bg-ground">
      <div className="mx-auto flex h-[72px] w-full max-w-[1320px] items-center gap-2 px-5 md:px-10 xl:h-[84px] xl:gap-4">
        <a href="#top" data-port="top" className="mr-2 flex rounded-sm xl:mb-4" aria-label="Purser, to the top"><Logo /></a>
        <nav aria-label="Page" data-route className="mr-auto hidden h-full items-stretch whitespace-nowrap xl:flex">
          {all.map((p, i) => p !== HELP ? <a key={p.id} href={`#${p.id}`} data-port={p.id} aria-current={i + 1 === at ? "location" : undefined} className={port(i)}>{p.label}</a> : (
          <Popover key={p.id} open={helps} onOpenChange={setHelps} className="w-[560px] p-3" trigger={<button type="button" data-port={p.id} className={cn(port(i), "gap-1.5")}>{p.label}<ChevronDown className="size-3.5" aria-hidden /></button>}>
            <ul className="grid grid-cols-2 gap-1">
              {PROBLEMS.map((p, i) => <li key={p.box}><button type="button" onClick={() => { setHelps(false); sendFor(i); }} className="w-full rounded px-3.5 py-2.5 text-left transition-colors hover:bg-sunken"><span className="block font-medium text-ink">{p.box}</span><span className="block text-sm text-muted">{p.answer}</span></button></li>)}
            </ul>
          </Popover>
          ))}
        </nav>
        <div className="flex items-center gap-1 max-xl:ml-auto xl:mb-4">{children}</div>
        <button id="stack-button" type="button" aria-expanded={open} aria-controls="stack-menu" aria-label={open ? "Close the menu" : "Open the menu"} onClick={() => setOpen(!open)} className={cn("stack-button xl:hidden", open && "is-open")}>
          <i /><i /><i />
        </button>
      </div>
      <Water loaded={Math.min(at, all.length)} all={all.length} />
      <div id="stack-menu" inert={!open} className={cn("stack-menu xl:hidden", open && "is-open")}>
        <nav aria-label="Menu" className="mx-auto flex min-h-full w-full max-w-[520px] flex-col px-5 pb-8 pt-7">
          <ul className="grid gap-2">
            {all.map((p, i) => (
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
