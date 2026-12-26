/** The website's head is our mark: a mast, and one white flag flying from it over the page. The black tail of the flag is the
    button. Four words on it, no more; the rest of the page is under "How it helps". On anything narrow the tail opens the menu. */
import { useEffect, useState, type ReactNode } from "react";
import { ChevronDown, Phone } from "lucide-react";
import { Link } from "react-router-dom";
import { cn } from "@/lib/cn";
import { NAME } from "@/lib/brand";
import { Popover } from "@/ui";
import { PROBLEMS, sendFor } from "./quay";

export interface Place { id: string; label: string; short: string; /** Stands on the flag itself */ main?: boolean }

/** The button is cut to the flag's tail, so it is as high as the flag. */
export const TAIL = "h-full rounded-none pl-7 pr-12 text-md focus-visible:ring-inset focus-visible:ring-offset-0 focus-visible:ring-ground/70";

/** The part of the page being read. */
function useHere(ids: string) {
  const [here, setHere] = useState("");
  useEffect(() => {
    const parts = ids.split(" ").flatMap((id) => document.getElementById(id) ?? []), seen = new Set<string>();
    const watch = new IntersectionObserver((all) => {
      all.forEach((e) => (e.isIntersecting ? seen.add(e.target.id) : seen.delete(e.target.id)));
      setHere(parts.find((p) => seen.has(p.id))?.id ?? "");
    }, { rootMargin: "-35% 0px -64% 0px" });
    parts.forEach((p) => watch.observe(p));
    return () => watch.disconnect();
  }, [ids]);
  return here;
}

const WORD = "flex h-10 items-center gap-1.5 rounded-full px-4 text-md transition-colors hover:bg-sunken hover:text-ink data-[state=open]:bg-sunken data-[state=open]:text-ink";

export function Head({ places, call, phone, door, tail, start }: { places: Place[]; call?: string; phone?: string | null; door: boolean; tail: ReactNode; start: ReactNode }) {
  const here = useHere(places.map((p) => p.id).join(" "));
  const [open, setOpen] = useState(false), [helps, setHelps] = useState(false);
  const main = places.filter((p) => p.main), more = places.filter((p) => !p.main);
  useEffect(() => {
    if (!open) return;
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); document.getElementById("menu-button")?.focus(); } };
    const wide = window.matchMedia("(min-width: 1024px)"), off = () => setOpen(false), page = document.getElementById("main");
    document.documentElement.style.overflow = "hidden"; if (page) page.inert = true; window.addEventListener("keydown", key); wide.addEventListener("change", off);
    return () => { document.documentElement.style.overflow = ""; if (page) page.inert = false; window.removeEventListener("keydown", key); wide.removeEventListener("change", off); };
  }, [open]);
  const word = (on: boolean) => cn(WORD, on ? "text-ink" : "text-muted");
  return (
    <header className="pointer-events-none sticky top-0 z-40 mx-auto w-full max-w-[1320px] px-5 pt-3 md:px-10 md:pt-5">
      <div className="mast pointer-events-auto relative">
        <div className="pennant flex h-14 items-center bg-panel pl-5 md:h-[68px] md:pl-7">
          <a href="#top" className="mr-auto rounded-sm font-head text-[23px] leading-none md:text-[26px]" aria-label={`${NAME}, to the top`}>{NAME}</a>
          <nav aria-label="Page" className="mr-auto hidden items-center gap-1 lg:flex">
            <Popover open={helps} onOpenChange={setHelps} align="center" className="mt-4 w-[720px] p-4" trigger={<button type="button" className={word(more.some((p) => p.id === here))}>How it helps<ChevronDown className="size-4" aria-hidden /></button>}>
              <div className="grid grid-cols-[1fr_200px] gap-4">
                <div><p className="px-3 pb-2 text-sm text-muted">What is on your desk?</p>
                  <ul className="grid grid-cols-2">{PROBLEMS.map((p, i) => <li key={p.box}><button type="button" onClick={() => { setHelps(false); sendFor(i); }} className="w-full rounded px-3 py-2 text-left transition-colors hover:bg-sunken">{p.box}</button></li>)}</ul>
                </div>
                <div className="border-l border-line pl-4"><p className="px-3 pb-2 text-sm text-muted">Look around</p>
                  <ul>{more.map((p) => <li key={p.id}><a href={`#${p.id}`} onClick={() => setHelps(false)} className="block rounded px-3 py-2 transition-colors hover:bg-sunken">{p.label}</a></li>)}</ul>
                </div>
              </div>
            </Popover>
            {main.map((p) => <a key={p.id} href={`#${p.id}`} aria-current={p.id === here ? "location" : undefined} className={word(p.id === here)}>{p.label}</a>)}
          </nav>
          <div className="hidden h-full items-center gap-1 lg:flex">
            {call && <a href={call} title={phone ?? undefined} aria-label={`Call ${phone}`} className={cn(WORD, "px-3 text-muted")}><Phone className="size-[18px]" aria-hidden /></a>}
            {door && <Link to="/sign-in" className={cn(WORD, "mr-3 text-ink")}>Sign in</Link>}
            {tail}
          </div>
          <button id="menu-button" type="button" aria-expanded={open} aria-controls="menu" onClick={() => setOpen(!open)} className="h-full bg-ink pl-5 pr-10 font-medium text-ground focus-visible:ring-inset focus-visible:ring-offset-0 focus-visible:ring-ground/70 lg:hidden">{open ? "Close" : "Menu"}</button>
        </div>
        <div id="menu" inert={!open} className={cn("absolute inset-x-0 top-full max-h-[calc(100dvh-84px)] overflow-y-auto bg-panel px-5 pb-6 pt-2 shadow-pop transition-[opacity,transform,visibility] duration-200 lg:hidden", open ? "visible" : "invisible -translate-y-2 opacity-0")}>
          <nav aria-label="Menu"><ul className="divide-y divide-line">
            {places.map((p) => <li key={p.id}><a href={`#${p.id}`} onClick={() => setOpen(false)} className="flex min-h-[52px] items-center justify-between gap-4"><span className="font-head text-xl">{p.label}</span><span className="text-sm text-muted">{p.short}</span></a></li>)}
          </ul></nav>
          <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-3" onClick={() => setOpen(false)}>
            {start}{door && <Link to="/sign-in" className="link">Sign in</Link>}{call && <a href={call} className="num link">{phone}</a>}
          </div>
        </div>
      </div>
    </header>
  );
}
