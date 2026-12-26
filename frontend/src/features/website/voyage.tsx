/** The line under the website's head is the water. Every word in the menu is a port, and a small ship calls at the one whose
    part of the page you are reading. It takes a container on board at each, and arrives loaded at the button. */
import { useEffect, useState, type RefObject } from "react";
import { cn } from "@/lib/cn";

const smooth = (t: number) => { const x = Math.min(1, Math.max(0, t)); return x * x * (3 - 2 * x); };

/** Where the ship is. Ports are the ids of the page's sections, in the page's order; the last is the button. */
export function useVoyage(head: RefObject<HTMLElement | null>, ports: string[]) {
  const [at, setAt] = useState(0);
  const route = ports.join(" ");
  useEffect(() => {
    const el = head.current!, ids = route.split(" "), ship = el.querySelector<HTMLElement>(".ship")!, wake = el.querySelector<HTMLElement>(".wake")!;
    let frame = 0, last = 0;
    const sail = () => {
      frame = 0;
      const line = window.innerHeight * 0.4, width = el.offsetWidth;
      const stops = ids.flatMap((id) => {
        const part = document.getElementById(id);
        return part ? [{ id, top: part.getBoundingClientRect().top }] : [];
      });
      const n = stops.filter((s) => s.top <= line).length;
      // Port 0 is under our name. Where the words do not fit, the ports lie evenly along the line.
      const x = (i: number) => {
        const mark = el.querySelector<HTMLElement>(i === 0 ? "[data-port=top]" : `[data-port="${stops[i - 1]!.id}"]`), box = mark?.getBoundingClientRect();
        return i > 0 && !el.querySelector<HTMLElement>("[data-route]")!.offsetWidth ? 40 + ((width - 80) * i) / stops.length : box?.width ? box.left + box.width / 2 : 60;
      };
      // It lies at the quay for the first half of a part, and sails during the second.
      const from = n ? stops[n - 1]!.top : -window.scrollY, to = stops[n]?.top;
      const way = to == null ? 0 : smooth(((line - from) / (to - from) - 0.5) * 2);
      const now = x(n) + (to == null ? 0 : (x(n + 1) - x(n)) * way);
      if (Math.abs(now - last) > 0.5) ship.dataset.back = String(now < last);
      last = now;
      ship.style.transform = `translateX(${now}px)`; wake.style.transform = `scaleX(${now / width})`;
      setAt(n);
    };
    const ask = () => { frame ||= requestAnimationFrame(sail); };
    ask();
    const watch = new ResizeObserver(ask);
    watch.observe(el); watch.observe(document.body);
    window.addEventListener("scroll", ask, { passive: true });
    return () => { cancelAnimationFrame(frame); watch.disconnect(); window.removeEventListener("scroll", ask); };
  }, [head, route]);
  return at;
}

const COLUMNS = 4;

export function Water({ loaded, all }: { loaded: number; all: number }) {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 h-px">
      <div className="wake absolute inset-x-0 -bottom-px h-0.5 origin-left bg-ink" style={{ transform: "scaleX(0)" }} />
      <div className="ship absolute bottom-0 left-0">
        <svg viewBox="0 0 64 28" className="ship-body absolute bottom-0 h-[17px] w-[39px] xl:h-7 xl:w-16">
          {/* The flag of our mark, on the bridge */}
          <path d="M6 1v8" className="stroke-ink" strokeWidth="1.2" />
          <path d="M7.4 1h7l-1.9 2.2 1.9 2.2h-7z" className="fill-ink" />
          <path d="M4.5 19V9h8v10z" className="fill-panel stroke-ink" strokeWidth="1.2" />
          <path d="M6.4 11.8h4.2" className="stroke-ink" strokeWidth="1.2" />
          {Array.from({ length: all }, (_, i) => (
            <rect key={i} x={16 + (i % COLUMNS) * 9.6} y={14 - Math.floor(i / COLUMNS) * 5.4} width="8.6" height="4.4" rx="0.6" strokeWidth="1" className={cn("ship-box stroke-ink", i % 3 === 1 ? "fill-ink" : "fill-panel", i < loaded && "is-loaded")} />
          ))}
          <path d="M1 19h61.5l-6.2 9H5z" className="fill-ink" />
        </svg>
      </div>
    </div>
  );
}
