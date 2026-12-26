import { describe, expect, it } from "vitest";
import { LAND } from "./land";
import { locate } from "./places";

/** The path back as rings, then the usual count of crossings to the east of a point. */
const rings = LAND.split("M").slice(1).map((part) => {
  const [head, ...rest] = part.split("l");
  let [x, y] = head.trim().split(" ").map(Number);
  const steps = (rest.join(" ").match(/-?\d+/g) ?? []).map(Number);
  const ring: [number, number][] = [[x, y]];
  for (let i = 0; i < steps.length; i += 2) ring.push([(x += steps[i]), (y += steps[i + 1])]);
  return ring;
});
const isLand = (lng: number, lat: number) => {
  const px = ((lng + 180) / 360) * 10000;
  const py = 5000 - (10000 / (2 * Math.PI)) * Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));
  let inside = false;
  for (const ring of rings) for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [[xi, yi], [xj, yj]] = [ring[i], ring[j]];
    if (yi > py !== yj > py && px < ((xj - xi) * (py - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
};

describe("the coastline", () => {
  it("has every continent where it belongs", () => {
    for (const city of ["Riyadh", "Frankfurt", "Delhi", "Johannesburg", "Chicago"]) { const [lng, lat] = locate(city)!; expect(isLand(lng, lat), city).toBe(true); }
    expect(isLand(134, -25)).toBe(true);
  });
  it("has open water between them, up to the far north", () => {
    for (const [lng, lat] of [[-40, 30], [70, -10], [-150, 20], [-160, 75], [0, 75]]) expect(isLand(lng, lat), `${lng} ${lat}`).toBe(false);
  });
});
