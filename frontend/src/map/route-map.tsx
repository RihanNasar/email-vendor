import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { cn } from "@/lib/cn";
import { LAND } from "./land";
import { lanePath, type Mode } from "./lanes";
import { locate, type Point } from "./places";

export interface Lane {
  key: string | number;
  from?: string | null;
  to?: string | null;
  mode?: Mode | null;
  /** How far along it is, 0 to 1. Leave out when there is nothing to place on the line. */
  progress?: number | null;
  /** Shown when someone points at it. */
  label?: string;
  href?: string;
  held?: boolean;
  strong?: boolean;
}
type XY = [number, number];
interface Box { x: number; y: number; w: number; h: number }

const WORLD = 10000;
const project = ([lng, lat]: Point): XY => [((lng + 180) / 360) * WORLD, WORLD / 2 - (WORLD / (2 * Math.PI)) * Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))];

/** Cuts the corners off a line three times over, which leaves a smooth one. */
function smooth(line: XY[]): XY[] {
  let points = line;
  for (let round = 0; round < 3 && points.length > 2; round++)
    points = [points[0], ...points.slice(0, -1).flatMap(([x, y], i): XY[] => {
      const [u, v] = points[i + 1];
      return [[x * 0.75 + u * 0.25, y * 0.75 + v * 0.25], [x * 0.25 + u * 0.75, y * 0.25 + v * 0.75]];
    }), points[points.length - 1]];
  return points;
}

/** The point a share of the way along, its heading, and the line cut there. */
function cut(line: XY[], share: number): { at: XY; angle: number; done: XY[]; left: XY[] } {
  const steps = line.slice(1).map(([x, y], i) => Math.hypot(x - line[i][0], y - line[i][1]));
  let rest = steps.reduce((a, b) => a + b, 0) * Math.min(0.9999, Math.max(0, share));
  let i = 0;
  while (i < steps.length - 1 && rest > steps[i]) rest -= steps[i++];
  const [a, b] = [line[i], line[i + 1]];
  const t = steps[i] ? rest / steps[i] : 0;
  const at: XY = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
  return { at, angle: (Math.atan2(b[1] - a[1], b[0] - a[0]) * 180) / Math.PI, done: [...line.slice(0, i + 1), at], left: [at, ...line.slice(i + 1)] };
}

const draw = (line: XY[]) => `M${line.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join("L")}`;
const overlaps = (a: Box, b: Box) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

/** Water is lettered in italics, as on a chart. */

interface Props {
  lanes: Lane[];
  className?: string;
  /** Room kept free of routes, in pixels, for whatever lies on top of the map. */
  inset?: { top?: number; right?: number; bottom?: number; left?: number };
  /** Says what the map shows, for people who cannot see it. */
  label: string;
}

/** A quiet map of the given lanes, land in white relief. Lines are the usual route, not a live position. Draws nothing for places it does not know. */
export default function RouteMap({ lanes, className, inset, label }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  useEffect(() => {
    const watch = new ResizeObserver(([entry]) => setSize({ w: Math.round(entry.contentRect.width), h: Math.round(entry.contentRect.height) }));
    if (host.current) watch.observe(host.current);
    return () => watch.disconnect();
  }, []);

  const paths = useMemo(() => lanes.flatMap((lane) => {
    const [from, to] = [locate(lane.from), locate(lane.to)];
    return from && to ? [{ lane, line: lanePath(from, to, lane.mode).map(project) }] : [];
  }), [lanes]);

  return (
    <div ref={host} role="img" aria-label={label} className={cn("overflow-hidden bg-sea", className)}>
      {size && size.w > 0 && size.h > 0 && <Chart paths={paths} size={size} inset={inset} />}
    </div>
  );
}

function Chart({ paths, size: { w, h }, inset }: { paths: { lane: Lane; line: XY[] }[]; size: { w: number; h: number }; inset?: Props["inset"] }) {
  const pad = { top: 34, right: 60, bottom: 34, left: 60, ...inset };
  const all = paths.flatMap((p) => p.line);
  // With nothing to show, look at the busiest water there is: Suez to Singapore.
  const xs = all.length ? all.map((p) => p[0]) : [5900, 8000];
  const ys = all.length ? all.map((p) => p[1]) : [4000, 5000];
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const scale = Math.min(Math.max(40, w - pad.left - pad.right) / Math.max(x1 - x0, 260), Math.max(40, h - pad.top - pad.bottom) / Math.max(y1 - y0, 160));
  const dx = pad.left + (w - pad.left - pad.right) / 2 - ((x0 + x1) / 2) * scale;
  const dy = pad.top + (h - pad.top - pad.bottom) / 2 - ((y0 + y1) / 2) * scale;
  const place = ([x, y]: XY): XY => [x * scale + dx, y * scale + dy];
  const [west, east] = [-dx / scale, (w - dx) / scale];
  // Siberia reaches a little past the edge of the world, hence the margin.
  const copies = [-1, 0, 1].filter((n) => (n + 1.05) * WORLD > west && (n - 0.05) * WORLD < east);

  // Several shipments on one lane share its line; each keeps its own marker.
  const lines = new Map<string, { lane: Lane; line: XY[]; furthest: number }>();
  const ends = new Map<string, XY>();
  for (const { lane, line } of paths) {
    const key = `${lane.from}|${lane.to}|${lane.mode}`;
    const seen = lines.get(key);
    const share = lane.progress ?? 0;
    if (seen) seen.furthest = Math.max(seen.furthest, share);
    else lines.set(key, { lane, line: smooth(line.map(place)), furthest: share });
    ends.set(lane.from!, place(line[0]));
    ends.set(lane.to!, place(line[line.length - 1]));
  }
  const markers = paths.flatMap(({ lane }) => (lane.progress == null ? [] : [{ lane, ...cut(lines.get(`${lane.from}|${lane.to}|${lane.mode}`)!.line, lane.progress) }]));

  const taken: Box[] = markers.map((m) => ({ x: m.at[0] - 9, y: m.at[1] - 9, w: 18, h: 18 }));
  const fit = (text: string, [x, y]: XY, char: number, must: boolean): { x: number; y: number; anchor: "start" | "end" | "middle" } | null => {
    const wide = text.length * char;
    const spots = [["start", 10, 4, 10], ["end", -10, 4, -10 - wide], ["middle", 0, -11, -wide / 2], ["middle", 0, 21, -wide / 2]] as const;
    for (const [anchor, ox, oy, left] of spots) {
      const box = { x: x + left, y: y + oy - 12, w: wide, h: 16 };
      if (box.x < 4 || box.x + box.w > w - 4 || box.y < 2 || box.y + box.h > h - 2 || taken.some((t) => overlaps(t, box))) continue;
      taken.push(box);
      return { x: x + ox, y: y + oy, anchor };
    }
    return must ? { x: x + 10, y: y + 4, anchor: "start" } : null;
  };
  const names = [...ends].map(([name, at]) => ({ name, at, spot: fit(name, at, 7.6, ends.size <= 2) }));

  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} className="block">
      <g fill="none" stroke="rgb(var(--sea-shoal))" strokeLinejoin="round">
        {copies.map((n) => <use key={n} href="#fp-land" transform={`translate(${dx + n * WORLD * scale} ${dy}) scale(${scale})`} strokeWidth={15 / scale} strokeOpacity={0.55} />)}
        {copies.map((n) => <use key={n} href="#fp-land" transform={`translate(${dx + n * WORLD * scale} ${dy}) scale(${scale})`} strokeWidth={7 / scale} />)}
      </g>
      <defs><path id="fp-land" d={LAND} /></defs>
      {copies.map((n) => <use key={n} href="#fp-land" transform={`translate(${dx + n * WORLD * scale} ${dy}) scale(${scale})`} fill="rgb(var(--land))" stroke="rgb(var(--land-coast))" strokeWidth={0.9 / scale} strokeLinejoin="round" />)}
      <g fill="none" strokeLinecap="round" strokeLinejoin="round">
        {[...lines.values()].map(({ lane, line, furthest }) => {
          const { done, left } = cut(line, furthest);
          const colour = lane.held ? "rgb(var(--over))" : "rgb(var(--ink))";
          return (
            <g key={lane.key} stroke={colour} strokeWidth={lane.strong ? 1.75 : 1.4}>
              <path d={draw(left)} strokeDasharray="0.5 6" />
              {furthest > 0 && <path d={draw(done)} />}
            </g>
          );
        })}
      </g>
      {names.map(({ name, at, spot }) => (
        <g key={name}>
          <circle cx={at[0]} cy={at[1]} r={3.5} fill="rgb(var(--panel))" stroke="rgb(var(--ink))" strokeWidth={1.5} />
          {spot && <text x={spot.x} y={spot.y} textAnchor={spot.anchor} className="fill-ink text-[13px]" stroke="rgb(var(--panel))" strokeOpacity={0.85} strokeWidth={3} paintOrder="stroke" strokeLinejoin="round">{name}</text>}
        </g>
      ))}
      {markers.map(({ lane, at, angle }) => {
        const shape = (
          <g transform={`translate(${at[0].toFixed(1)} ${at[1].toFixed(1)}) rotate(${angle.toFixed(0)}) scale(0.82)`} fill={lane.held ? "rgb(var(--over))" : "rgb(var(--ink))"} stroke="rgb(var(--ground))" strokeWidth={1.75} strokeLinejoin="round">
            <circle r={14} fill="transparent" stroke="none" />
            {lane.mode === "air" ? <path d="M11 0L-7 7.5L-3.5 0L-7-7.5Z" /> : lane.mode === "sea" ? <path d="M12 0C8 4 4 5.2-1 5.2H-9V-5.2H-1C4-5.2 8-4 12 0Z" /> : <rect x={-7} y={-5} width={14} height={10} rx={2} />}
            {lane.label && <title>{lane.label}</title>}
          </g>
        );
        return lane.href ? <Link key={lane.key} to={lane.href} aria-label={lane.label} className="[&:hover_path]:brightness-110">{shape}</Link> : <g key={lane.key}>{shape}</g>;
      })}
    </svg>
  );
}
