/** The website's head is one plain sentence, and its dark words are the menu. No box, no line, nothing that moves. On a phone the
    sentence opens to the whole screen (sentence.tsx). */
import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { cn } from "@/lib/cn";
import { NAME } from "@/lib/brand";
import { Popover } from "@/ui";
import { PROBLEMS, sendFor } from "./quay";
import { Sentence } from "./sentence";

export interface Place { id: string; label: string; short: string; /** Has a word in the sentence. */ main?: boolean }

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

export const WORD = "rounded-sm text-ink decoration-1 underline-offset-[6px] hover:underline data-[state=open]:underline";

export function Head({ places, call, phone, door, price, talk, start }: { places: Place[]; call?: string; phone?: string | null; door: boolean; /** The lowest, by the month */ price?: string; talk: ReactNode; start: ReactNode }) {
  const here = useHere(places.map((p) => p.id).join(" "));
  const [open, setOpen] = useState(false), [helps, setHelps] = useState(false);
  const has = (id: string) => places.some((p) => p.id === id), more = places.filter((p) => !p.main);
  useEffect(() => {
    if (!open) return;
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); document.getElementById("menu-button")?.focus(); } };
    const wide = window.matchMedia("(min-width: 1024px)"), off = () => setOpen(false), page = document.getElementById("main");
    document.documentElement.style.overflow = "hidden"; if (page) page.inert = true; window.addEventListener("keydown", key); wide.addEventListener("change", off);
    return () => { document.documentElement.style.overflow = ""; if (page) page.inert = false; window.removeEventListener("keydown", key); wide.removeEventListener("change", off); };
  }, [open]);
  const word = (on: boolean) => cn(WORD, on && "underline");
  const to = (id: string, name: string, text: string) => <a href={`#${id}`} aria-label={name} aria-current={id === here ? "location" : undefined} className={word(id === here)}>{text}</a>;
  return (
    <header className="sticky top-0 z-40 bg-ground">
      <div className="mx-auto flex h-16 w-full max-w-[1320px] items-center gap-6 px-5 text-md md:h-20 lg:text-lg md:px-10">
        <nav aria-label="Page" className="mr-auto flex items-baseline gap-[0.3em] whitespace-nowrap text-muted">
          <a href="#top" className={cn("rounded-sm font-medium text-ink transition-opacity max-lg:text-lg", open && "opacity-0")} aria-label={`${NAME}, to the top`}>{NAME}</a>
          <span className="hidden lg:inline">
            <Popover open={helps} onOpenChange={setHelps} className="mt-4 w-[720px] p-4" trigger={<button type="button" aria-label="How it helps" className={word(more.some((p) => p.id === here))}>helps</button>}>
              <div className="grid grid-cols-[1fr_200px] gap-4">
                <div><p className="px-3 pb-2 text-sm text-muted">What is on your desk?</p>
                  <ul className="grid grid-cols-2">{PROBLEMS.map((p, i) => <li key={p.box}><button type="button" onClick={() => { setHelps(false); sendFor(i); }} className="w-full rounded px-3 py-2 text-left transition-colors hover:bg-sunken">{p.box}</button></li>)}</ul>
                </div>
                <div className="border-l border-line pl-4"><p className="px-3 pb-2 text-sm text-muted">Look around</p>
                  <ul>{more.map((p) => <li key={p.id}><a href={`#${p.id}`} onClick={() => setHelps(false)} className="block rounded px-3 py-2 transition-colors hover:bg-sunken">{p.label}</a></li>)}</ul>
                </div>
              </div>
            </Popover>
            {" "}with this, has these {to("features", "Features", "features")}{has("pricing") && <>, at this {to("pricing", "The price", "price")}</>}. {to("ask", "Questions", "Questions?")}
          </span>
        </nav>
        <div className="hidden items-baseline gap-7 lg:flex">
          {door && <Link to="/sign-in" className={WORD}>Sign in</Link>}
          {talk}
        </div>
        <button id="menu-button" type="button" aria-expanded={open} aria-controls="menu" onClick={() => setOpen(!open)} className="-mr-3 h-11 rounded-sm px-3 lg:hidden">{open ? "Close" : "Menu"}</button>
      </div>
      <div id="menu" inert={!open} className={cn("absolute inset-x-0 top-0 -z-10 flex h-dvh flex-col overflow-y-auto overflow-x-hidden bg-ground px-5 pb-6 pt-16 transition-[opacity,visibility] md:px-10 md:pt-20 lg:hidden", open ? "visible opacity-100" : "invisible opacity-0 duration-200")}>
        <Sentence places={places} here={here} open={open} price={price} onGo={() => setOpen(false)} />
        <div className={cn("flex flex-wrap items-center gap-x-6 gap-y-3 transition-opacity duration-500", open ? "opacity-100 delay-500" : "opacity-0")} onClick={() => setOpen(false)}>
          {start}{door && <Link to="/sign-in" className="link">Sign in</Link>}{call && <a href={call} className="num link">{phone}</a>}
        </div>
      </div>
    </header>
  );
}
