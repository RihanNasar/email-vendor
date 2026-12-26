/** Ships call one after another. While one lies at the quay each crane sets its box on board and takes the next from a truck. */
import * as T from "three";
import { box, Boxes, HIGH, Parts, pick, random, smooth, type Tone } from "./kit";
import { rock, ship, tug, type Ship } from "./ship";
import type { Play } from "./stage";

const QUAY = 3.2, SEA = -18.2, LANE = -8.5, ROUND = 26, STAY = 9.5, APART = 196, BERTH = 4, BOOM = QUAY + 30;

function crane(x: number) {
  const group = new T.Group(), p = new Parts(), w = 8, q = QUAY, top = BOOM, z = 0, back = -14; group.position.set(x, 0, SEA);
  for (const s of [-w, w]) {
    const t = s * 0.86; p.bar([s, q, z], [t, top, z], 1.15).bar([s, q, back], [t, top, back], 1.15).bar([s, q + 9, z], [s, q + 9, back], 0.9).bar([s * 0.95, q + 9, z], [s * 0.87, top - 3, back], 0.5).bar([t, top, z], [t, top, back], 1);
    p.add(box(3.4, 1.5, 1.7), "soft", s, q + 0.7, z).add(box(3.4, 1.5, 1.7), "soft", s, q + 0.7, back);
  }
  for (const d of [z, back]) p.bar([-w, q + 9, d], [w, q + 9, d], 0.9).bar([-w * 0.86, top, d], [w * 0.86, top, d], 1);
  for (const s of [-2.1, 2.1]) {
    const m = s * 0.7; p.bar([s, top + 1.3, back - 13], [s, top + 1.3, z + 27], 1);
    p.bar([m, top + 13, z - 2], [s, top + 1.6, z + 23], 0.3).bar([m, top + 13, z - 2], [s, top + 1.6, z + 12], 0.3).bar([m, top + 13, z - 2], [s, top + 1.6, back - 11], 0.3).bar([s * 2.6, top, z], [m, top + 13, z - 2], 0.75).bar([s * 2.6, top, back], [m, top + 13, z - 2], 0.4);
  }
  for (let k = 0; k < 9; k++) p.bar([-2.1, top + 1.3, back - 12 + k * 6.4], [2.1, top + 1.3, back - 12 + k * 6.4], 0.4);
  p.bar([-1.5, top + 13, z - 2], [1.5, top + 13, z - 2], 0.6).add(box(7, 4, 7.5), "clay", 0, top + 4, back - 6).build(group);
  const trolley = new T.Group(), hook = new T.Group(), load = new Boxes(), ropes = new T.Group(); group.add(trolley); trolley.add(hook, ropes);
  new Parts().add(box(5.4, 1, 3.2), "soft", 0, top + 0.6).add(box(2, 2.2, 2), "ink", 3.6, top - 1).build(trolley);
  new Parts().add(box(6, 0.5, 2.3), "soft", 0, 2.95).build(hook); load.add(0, 0, 0, "ink"); load.build(hook);
  const rope = new Parts(); for (const a of [-1.9, 1.9]) for (const b of [-0.8, 0.8]) rope.add(box(0.12, 1, 0.12).translate(0, -0.5, 0), "ink", a, 0, b); rope.build(ropes); ropes.position.y = top + 0.4;
  return { group, load: load.items[0], boxes: load, place(out: number, height: number) { trolley.position.z = out; hook.position.y = height; ropes.scale.y = top + 0.4 - (height + 3.1); } };
}

function truck() {
  const group = new T.Group(), p = new Parts(), load = new Boxes(); load.add(-0.8, 1.35, 0, "ink"); load.build(group);
  p.add(box(8.4, 0.5, 2.3), "soft", 0, 1).add(box(1.7, 2.4, 2.3), "clay", 4.4, 2).add(box(0.1, 0.8, 2), "ink", 5.27, 2.4);
  for (const x of [-3.3, -2, 2.6, 4.4]) p.add(new T.CylinderGeometry(0.5, 0.5, 2.5, 12).rotateX(Math.PI / 2), "ink", x, 0.5); p.build(group);
  group.position.y = QUAY; return { group, load: load.items[0], boxes: load };
}

export function port(root: T.Group): Play {
  const r = random(11), still = new Parts(), yard = new Boxes();
  still.add(box(620, QUAY, 34), "plate", 0, QUAY / 2, -32).add(box(620, 0.5, 0.8), "soft", 0, QUAY + 0.2, -15.6).add(box(620, 0.02, 90), "plate", 0, QUAY, -93.8);
  for (const z of [SEA, SEA - 14]) still.add(box(620, 0.1, 0.3), "soft", 0, QUAY + 0.05, z);
  for (let i = -26; i < 27; i++) still.add(new T.CylinderGeometry(0.34, 0.44, 0.9, 10), "ink", i * 9.5, QUAY + 0.45, -16.5);
  [[-176, 7, 3], [-122, 6, 3], [-74, 7, 4], [-20, 6, 4], [28, 7, 4], [82, 7, 3], [136, 7, 4]].forEach(([x, n, high], b) => {
    for (let i = 0; i < n; i++) for (let j = 0; j < 5; j++) for (let k = 0, top = Math.min(high, 1 + Math.floor(r() * high + 0.35)); k < top; k++) yard.add(x + i * 6.7, QUAY + k * HIGH, -55 + j * 2.62, pick(r, 0.05), b * 100 + i * 10 + j);
  });
  still.build(root); yard.build(root);

  const bays: [number, number][] = [[3, 3], [8, 3]], where = bays.map(([bay]) => BERTH - 30.5 + bay * 7.15);
  const calls: Ship[] = [7, 23].map((seed) => ship({ seed, open: bays })), tugs = calls.map((s) => { const t = tug(); t.group.position.set(-68, 0, 13); t.group.rotation.y = 0.16; s.group.add(t.group); return t; });
  const cranes = where.map(crane), trucks = where.map(truck), coaster = ship({ L: 52, B: 11, bays: 4, high: 0.55, seed: 5, ink: 0.12 });
  coaster.group.rotation.y = Math.PI; coaster.group.position.z = 27;
  root.add(...calls.map((s) => s.group), ...cranes.map((c) => c.group), ...trucks.map((t) => t.group), coaster.group);
  const row = 1.25, show = (it: { shown: boolean; dirty: boolean }, on: boolean) => { if (it.shown !== on) { it.shown = on; it.dirty = true; } };
  const tone = (n: number): Tone => (n % 3 === 1 ? "clay" : "ink"), paint = (b: Boxes, i: number, to: Tone) => { if (b.items[i].tone !== to) { b.items[i].tone = to; b.repaint(); } };

  return {
    boxes: [yard, ...calls.map((s) => s.boxes), coaster.boxes],
    moving: [...cranes.map((c) => c.boxes), ...trucks.map((t) => t.boxes)],
    waters: [...calls.map((s) => s.water), ...tugs.map((t) => t.water), coaster.water],
    view: { dir: [-0.36, 0.5, 1], at: [2, 20, -8], width: 178, sway: 0.03, turn: 0.42 },
    at(time) {
      // Starts as the lines are let go, so the first thing anyone sees is a ship on the move.
      const clock = time + 9.4, n = Math.floor(clock / ROUND), t = clock - n * ROUND, sail = (x: number) => smooth(STAY, ROUND, x), go = sail(t), speed = Math.min(1, Math.abs(sail(t + 0.05) - sail(t - 0.05)) * 85);
      calls.forEach((s, i) => {
        const here = (n + i) % 2 === 0; s.group.position.x = BERTH + (here ? go : go - 1) * APART;
        s.water.set(time, speed); tugs[i].water.set(time, speed); rock(s, time + i * 2); tugs[i].group.children[0].position.y = Math.sin(time * 1.7 + i) * 0.12;
        s.slots.forEach((slot, k) => show(slot, here && t - k * 1.1 > 3.2));
      });
      cranes.forEach((c, k) => {
        const u = t - k * 1.1, up = 27.6, deck = 5.7 + 4 * HIGH, bed = QUAY + 1.35, sea = -SEA + row;
        const out = u < 10 ? sea + (LANE - sea) * smooth(5, 9, u) : LANE + (sea - LANE) * smooth(15.5, 20.5, u);
        const height = u < 4.5 ? up + (deck - up) * smooth(0.2, 3.1, u) * (1 - smooth(3.4, 5.6, u)) : u < 9 ? deck + (up - deck) * smooth(3.4, 5.6, u) : up + (bed - up) * smooth(9, 12, u) * (1 - smooth(12.5, 15.4, u));
        c.place(out, height); const mine = u < 3.2 ? n : n + 1; show(c.load, u < 3.2 || u > 12.3); paint(c.boxes, 0, tone(mine + k)); calls.forEach((s) => { const i = s.boxes.items.indexOf(s.slots[k]); if (s.slots[k].shown) return; paint(s.boxes, i, tone(n + k)); });
        const tr = trucks[k], arrive = smooth(3, 8.5, u), leave = smooth(13.4, 20, u); tr.group.position.set(where[k] + 0.8 - (1 - arrive) * (150 + k * 36) + leave * (190 - k * 36), QUAY, SEA + LANE); show(tr.load, u < 12.3); paint(tr.boxes, 0, tone(n + 1 + k));
      });
      const x = 150 - ((time * 6.2 + 92) % 310); coaster.group.position.x = x; coaster.water.set(time, 0.8); rock(coaster, time * 1.2, 1.4);
    },
  };
}
