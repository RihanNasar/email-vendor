/** White clay on our own ground, alive where the machine can do it. A still picture of the same moment comes first, and stays for everyone else. */
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Pause, Play } from "lucide-react";
import { cn } from "@/lib/cn";
import type { Stage } from "./live/stage";

const FILES = import.meta.glob<string>("./scenes/*.webp", { eager: true, import: "default", query: "?url" });
const file = (name: string) => FILES[`./scenes/${name}.webp`];
const SIZE = { port: [2400, 1240], stack: [1440, 1260], away: [2400, 1000] } as const;

/** Paused once, paused everywhere. Someone who asked their device for less motion starts paused, and can still press play. */
let paused = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const listeners = new Set<() => void>();
const usePaused = () => useSyncExternalStore((f) => { listeners.add(f); return () => { listeners.delete(f); }; }, () => paused);
const setPaused = (v: boolean) => { paused = v; listeners.forEach((f) => f()); };
const wanted = () => "WebGL2RenderingContext" in window;

export function Scene({ name, alt, sizes = "100vw", focus = [0.5, 0.5], className, controls }: { name: keyof typeof SIZE; alt: string; sizes?: string; focus?: [number, number]; className?: string; controls?: string }) {
  const [width, height] = SIZE[name], still = usePaused(), [live, setLive] = useState(false), [failed, setFailed] = useState(() => !wanted());
  const canvas = useRef<HTMLCanvasElement>(null), stage = useRef<Stage | null>(null), seen = useRef(false), [focusX, focusY] = focus;
  useEffect(() => {
    const el = canvas.current; if (!el || failed) return;
    let gone = false, asked = false;
    const give = () => { if (!gone) { setLive(false); setFailed(true); } };
    const go = () => stage.current?.run(seen.current && !paused && !document.hidden);
    const load = async () => {
      try {
        const { start } = await import("./live/stage"); if (gone) return;
        if (paused) await new Promise<void>((play) => { const check = () => { if (!paused || gone) { listeners.delete(check); play(); } }; listeners.add(check); }); if (gone) return;
        stage.current = start(el, name, SIZE[name], [focusX, focusY], { ready: () => setLive(true), slow: give }); go();
      } catch { give(); }
    };
    // The code is fetched when the picture is near, the clock runs only while it is on the screen.
    const near = new IntersectionObserver((all) => { if (asked || !all.some((e) => e.isIntersecting)) return; asked = true; void load(); }, { rootMargin: "500px" });
    const inView = new IntersectionObserver((all) => { seen.current = all.at(-1)!.isIntersecting; go(); });
    near.observe(el); inView.observe(el); listeners.add(go); document.addEventListener("visibilitychange", go); el.addEventListener("webglcontextlost", give);
    return () => { gone = true; near.disconnect(); inView.disconnect(); listeners.delete(go); document.removeEventListener("visibilitychange", go); el.removeEventListener("webglcontextlost", give); stage.current?.stop(); stage.current = null; };
  }, [name, failed, focusX, focusY]);
  const img = (
    <img src={file(name)} srcSet={`${file(`${name}-small`)} ${width / 2}w, ${file(name)} ${width}w`} sizes={sizes} width={width} height={height}
      loading="lazy" decoding="async" alt={alt} className={"size-full object-cover"} style={{ objectPosition: `${focusX * 100}% ${focusY * 100}%` }} />
  );
  return (
    <div className="relative">
      <div className={cn("relative", className)}>
        {img}
        {!failed && <canvas ref={canvas} aria-hidden className={cn("absolute inset-0 size-full cursor-grab touch-pan-y select-none active:cursor-grabbing", live ? "opacity-100 transition-opacity duration-700" : "opacity-0")} />}
      </div>
      {!failed && controls && (live || still) && (
        <div className={cn("absolute z-20 flex items-center gap-3 text-sm text-muted", controls)}>
          {live && <><span className="max-md:hidden">Drag to look around. Point at a box to lift it, click to paint it.</span><span className="md:hidden">Swipe to look around</span></>}
          <button type="button" onClick={() => setPaused(!still)} aria-label={still ? "Play the animation" : "Pause the animation"} className="grid size-11 place-items-center rounded-full border border-line bg-ground text-ink hover:bg-panel">{still ? <Play className="size-4" aria-hidden /> : <Pause className="size-4" aria-hidden />}</button>
        </div>
      )}
    </div>
  );
}
