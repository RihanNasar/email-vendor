import * as T from "three";
import { Boxes, HIGH, Parts, random, smooth } from "./kit";
import { rock, ship, Water } from "./ship";
import type { Play } from "./stage";

/** Every box in the front is looked at in turn, and the one that is wrong comes out. */
export function stack(root: T.Group): Play {
  const r = random(3), boxes = new Boxes(), front: { i: number; k: number; n: number }[] = []; let wrong = 0;
  for (let i = 0; i < 5; i++) for (let j = 0; j < 4; j++) for (let k = 0; k < 5; k++) {
    if (k === 4 && (i + j) % 3 === 0) continue;
    const red = j === 3 && i === 1 && k === 2; if (red) wrong = boxes.items.length; else if (j === 3) front.push({ i, k, n: boxes.items.length });
    boxes.add(i * 6.35 - 12.7, k * HIGH, j * 2.55 - 5, red ? "red" : r() < 0.25 ? "soft" : "clay", i * 10 + j);
  }
  boxes.build(root);
  return {
    boxes: [boxes], moving: [], waters: [], view: { dir: [0.75, 0.62, 1], at: [1, 5.6, 0], width: 43, sway: 0.09, turn: 0.75 },
    at(time) {
      const t = (time + 6) % 13;
      for (const f of front) { const it = boxes.items[f.n], d = t - (f.i * 0.42 + (4 - f.k) * 0.16), out = d > 0 && d < 1.1 ? Math.sin((d / 1.1) * Math.PI) ** 2 * 0.95 : 0; if (it.out !== out) { it.out = out; it.dirty = true; } }
      const it = boxes.items[wrong]; it.out = 5.1 * smooth(2, 4, t) * (1 - smooth(11.4, 13, t)); it.dirty = true;
    },
  };
}

/** Under way. The ship keeps its place in the picture and the sea goes by. */
export function away(root: T.Group): Play {
  const main = ship({ L: 104, bays: 12, ink: 0.07, seed: 7 }), other = ship({ L: 52, B: 11, bays: 4, high: 0.55, seed: 9, ink: 0.12 }), across = 330;
  other.group.rotation.y = Math.PI; root.add(main.group, other.group);
  const buoys = [[0, 24], [120, 40], [215, 21], [70, -38], [270, -52]].map(([x, z]) => {
    const group = new T.Group(), body = new T.Group(); group.add(body); group.position.z = z;
    new Parts().add(new T.CylinderGeometry(1.1, 1.3, 1.2, 18), "ink", 0, 0.5).add(new T.CylinderGeometry(0.2, 0.75, 3, 12), "clay", 0, 2.6).add(new T.SphereGeometry(0.42, 12, 8), "ink", 0, 4.4).build(body);
    root.add(group); return { x, group, body, water: new Water(group, 2.4, 2.4) };
  });
  return {
    boxes: [main.boxes, other.boxes], moving: [], waters: [main.water, other.water, ...buoys.map((b) => b.water)],
    view: { dir: [-0.34, 1.05, 0.9], at: [-26, 4, 0], width: 215, sway: 0.03, turn: 0.5 },
    at(time) {
      main.group.position.set(Math.sin(time * 0.16) * 7, 0, Math.sin(time * 0.11) * 1.5); main.group.rotation.y = Math.sin(time * 0.13) * 0.025; main.water.set(time, 1); rock(main, time, 1.8);
      const past = (from: number, v: number) => across / 2 - 26 - ((time * v + from) % across);
      other.group.position.set(past(60, 15), 0, -46); other.water.set(time, 1); rock(other, time * 1.2, 2);
      for (const b of buoys) { b.group.position.x = past(b.x, 9); b.body.rotation.set(Math.sin(time * 1.3 + b.x) * 0.1, 0, Math.sin(time * 1.1 + b.x) * 0.12); b.water.set(time, 0); }
    },
  };
}
