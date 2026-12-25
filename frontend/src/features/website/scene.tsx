/** Pictures of white clay on our own ground, so they lie on the page without an edge. How they are made: docs/scenes. */
import { cn } from "@/lib/cn";

const FILES = import.meta.glob<string>("./scenes/*.webp", { eager: true, import: "default", query: "?url" });
const file = (name: string) => FILES[`./scenes/${name}.webp`];
const SIZE = { port: [2400, 1240], stack: [1440, 1260], away: [2400, 1000] } as const;

/** One picture for the light page and one for the dark. The one that is not shown is never loaded. */
export function Scene({ name, alt, sizes = "100vw", className }: { name: keyof typeof SIZE; alt: string; sizes?: string; className?: string }) {
  const [width, height] = SIZE[name];
  const img = (tone: "" | "-dark", show: string) => (
    <img src={file(name + tone)} srcSet={`${file(`${name}${tone}-small`)} ${width / 2}w, ${file(name + tone)} ${width}w`} sizes={sizes} width={width} height={height}
      loading="lazy" decoding="async" alt={alt} className={cn("size-full object-cover", show)} style={{ objectPosition: "inherit" }} />
  );
  return <div className={className}>{img("", "dark:hidden")}{img("-dark", "hidden dark:block")}</div>;
}
