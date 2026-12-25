import { describe, expect, it } from "vitest";
import { distance, lanePath } from "./lanes";
import { locate } from "./places";

const near = (path: [number, number][], at: [number, number], km = 350) => path.some((p) => distance(p, at) < km);
const lane = (from: string, to: string, mode: "sea" | "air" | "road" = "sea") => lanePath(locate(from)!, locate(to)!, mode);
const SUEZ: [number, number] = [32.5, 30], MALACCA: [number, number] = [101, 3], GOOD_HOPE: [number, number] = [18, -35], PANAMA: [number, number] = [-79.7, 9];

describe("locate", () => {
  it("finds a place however it is written", () => {
    expect(locate("Jebel Ali Port, UAE")).toEqual(locate("jebel ali"));
    expect(locate("Nhava Sheva (JNPT)")).toEqual(locate("JNPT"));
    expect(locate("São Paulo")).not.toBeNull();
  });
  it("says so when it does not know", () => {
    expect(locate("Warehouse 14")).toBeNull();
    expect(locate(null)).toBeNull();
  });
});

describe("lanePath", () => {
  it("sends ships the way ships go", () => {
    expect(near(lane("Shanghai", "Jeddah"), MALACCA)).toBe(true);
    expect(near(lane("Shanghai", "Jeddah"), SUEZ)).toBe(false);
    expect(near(lane("Hamburg", "Jeddah"), SUEZ)).toBe(true);
    expect(near(lane("Hamburg", "Jeddah"), GOOD_HOPE)).toBe(false);
    expect(near(lane("Shanghai", "Savannah"), PANAMA) || near(lane("Shanghai", "Savannah"), SUEZ)).toBe(true);
  });
  it("reaches every coast from every other", () => {
    for (const port of ["Los Angeles", "New York", "Santos", "Durban", "Sydney", "Auckland", "Gdansk", "Constanta", "Tuticorin", "Kuwait City", "Manila", "Callao", "Lagos", "Houston"])
      expect(lane("Shanghai", port).length, port).toBeGreaterThan(3);
  });
  it("keeps a Pacific crossing in one piece", () => {
    const path = lane("Shanghai", "Los Angeles");
    for (let i = 1; i < path.length; i++) expect(Math.abs(path[i][0] - path[i - 1][0])).toBeLessThan(180);
  });
  it("starts and ends at the two places", () => {
    for (const mode of ["sea", "air", "road"] as const) {
      const path = lane("Mumbai", "Dubai", mode);
      expect(distance(path[0], locate("Mumbai")!)).toBeLessThan(1);
      expect(distance(path[path.length - 1], locate("Dubai")!)).toBeLessThan(1);
    }
  });
});
