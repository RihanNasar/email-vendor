import { useEffect, useRef, useState } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import { ChevronDown, Menu as MenuIcon } from "lucide-react";
import { cn } from "@/lib/cn";
import { Menu, MenuItem } from "@/ui";
import { ALSO, isAt, MAIN, type Badges, type Place } from "./places";

/** Work that waits for a person, so it is ochre. */
const Count = ({ n, on, className }: { n: number; on?: boolean; className?: string }) => (
  <span className={cn("num grid h-[18px] min-w-[18px] place-items-center rounded-full px-1 text-[11.5px] font-medium leading-none", on ? "bg-flag text-flag-ink" : "bg-flag-soft text-flag-text", className)}>{n > 99 ? "99+" : n}</span>
);

const ROW = "flex h-full items-center gap-1 min-[1600px]:gap-1.5";
const WORD = "relative flex h-9 items-center gap-1.5 whitespace-nowrap pl-2.5 pr-3.5 text-base";
const LINK = cn(WORD, "place-link rounded-sm transition-colors focus-visible:ring-edge focus-visible:ring-offset-1 focus-visible:ring-offset-panel");
const Rule = () => <span aria-hidden className="mx-1 hidden h-4 w-px bg-line min-[1400px]:block" />;

/**
 * Our mark is a flag on a mast, and so is the place you are on. The flag is a second copy of the whole row, white on ink,
 * cut to the shape of a flag around one word. Moving the cut moves the flag, and words turn white exactly where it passes.
 */
export function TopNav({ badges }: { badges: Badges }) {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const row = useRef<HTMLDivElement>(null);
  const [spot, setSpot] = useState<{ x: number; w: number } | null>(null);
  const also = ALSO.find((i) => isAt(i.to, pathname));
  const here = MAIN.find((i) => isAt(i.to, pathname)) ?? also;

  useEffect(() => {
    const el = row.current!;
    // The same place can be a word of its own or stand under More; the one that shows counts.
    const marks = [...el.querySelectorAll<HTMLElement>("[data-here]")];
    const measure = () => {
      const mark = marks.find((m) => m.offsetWidth > 0);
      setSpot(mark ? { x: mark.offsetLeft, w: mark.offsetWidth } : null);
    };
    const watch = new ResizeObserver(measure);
    [el, ...marks].forEach((m) => watch.observe(m));
    return () => watch.disconnect();
  }, [here]);

  const inside = (i: Place, on?: boolean) => <>{i.label}{!!(i.badge && badges[i.badge]) && <Count n={badges[i.badge]} on={on} />}</>;
  const link = (i: Place) => (
    <NavLink key={i.to} to={i.to} end={i.to === "/"} data-here={i === here || undefined} className={cn(LINK, i === here ? "text-ink" : "text-muted hover:text-ink")}>{inside(i)}</NavLink>
  );
  const word = (i: Place) => <span key={i.to} className={WORD}>{inside(i, true)}</span>;
  const more = <>{also?.label ?? "More"}<ChevronDown className="size-3.5" aria-hidden /></>;

  return (
    <nav aria-label="Main" className="h-full">
      <div ref={row} className={cn(ROW, "relative")}>
        {MAIN.map(link)}
        <Rule />
        <span className="hidden items-center gap-1 min-[1600px]:gap-1.5 min-[1400px]:flex">{ALSO.map(link)}</span>
        <span className="min-[1400px]:hidden">
          <Menu align="start" trigger={<button type="button" data-here={also ? true : undefined} className={cn(LINK, also ? "text-ink" : "text-muted hover:text-ink")}>{more}</button>}>
            {ALSO.map((i) => <MenuItem key={i.to} icon={<i.icon />} onSelect={() => navigate(i.to)}>{i.label}</MenuItem>)}
          </Menu>
        </span>
        {spot && (
          <div aria-hidden className="hoist pointer-events-none absolute inset-0">
            <div className={cn(ROW, "place-flag absolute inset-y-0 -left-2 right-0 bg-ink pl-2 text-ground")} style={{ clipPath: flagAt(spot.x + 8, spot.w) }}>
              {MAIN.map(word)}
              <Rule />
              <span className="hidden items-center gap-1 min-[1600px]:gap-1.5 min-[1400px]:flex">{ALSO.map(word)}</span>
              <span className={cn(WORD, "min-[1400px]:hidden")}>{more}</span>
            </div>
          </div>
        )}
      </div>
    </nav>
  );
}

/** A mast down to the line, and a flag 36px high with the notch of our mark. One shape, so they never come apart. */
const flagAt = (x: number, w: number) => {
  const [top, middle, low] = ["calc(50% - 18px)", "50%", "calc(50% + 18px)"];
  const mast = [[x - 5, "100%"], [x - 5, "calc(50% - 21px)"], [x - 3, "calc(50% - 21px)"], [x - 3, middle]];
  const flag = [[x, middle], [x, top], [x + w, top], [x + w - 8, middle], [x + w, low], [x, low], [x, middle]];
  return `polygon(${[...mast, ...flag, [x - 3, middle], [x - 3, "100%"]].map(([a, b]) => `${a}px ${b}`).join(", ")})`;
};

/** The same flag on a phone, behind the picture. */
export function BottomNav({ badges, onMore }: { badges: Badges; onMore: () => void }) {
  const { pathname } = useLocation();
  const main = MAIN.findIndex((i) => isAt(i.to, pathname));
  const at = main >= 0 ? main : ALSO.some((i) => isAt(i.to, pathname)) ? MAIN.length : -1;
  const cell = "relative flex h-16 flex-col items-center justify-center gap-1.5 text-xs transition-colors focus-visible:ring-inset focus-visible:ring-offset-0";
  const icon = (i: number) => cn("size-5 stroke-[1.6] transition-colors duration-300", i === at && "text-ground");
  return (
    <nav aria-label="Main" className="relative grid shrink-0 grid-cols-5 border-t border-line bg-panel pb-[env(safe-area-inset-bottom)] lg:hidden">
      {at >= 0 && (
        <span aria-hidden className="place-slide absolute left-0 top-0 flex h-16 w-1/5 justify-center" style={{ transform: `translateX(${at * 100}%)` }}>
          <span className="hoist relative mt-1.5 h-[30px] w-10"><i className="absolute -left-[5px] -top-0.5 h-10 w-0.5 rounded-full bg-ink" /><i className="place-cut absolute inset-0 bg-ink" /></span>
        </span>
      )}
      {MAIN.map((p, i) => (
        <NavLink key={p.to} to={p.to} end={p.to === "/"} className={cn(cell, i === at ? "font-medium text-ink" : "text-muted")}>
          <p.icon className={icon(i)} aria-hidden />{p.label}
          {!!(p.badge && badges[p.badge]) && <Count n={badges[p.badge]} on={i === at} className="absolute left-1/2 top-1 ml-[21px]" />}
        </NavLink>
      ))}
      <button type="button" onClick={onMore} className={cn(cell, at === MAIN.length ? "font-medium text-ink" : "text-muted")}><MenuIcon className={icon(MAIN.length)} aria-hidden />More</button>
    </nav>
  );
}
