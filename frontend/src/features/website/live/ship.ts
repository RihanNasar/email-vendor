import * as T from "three";
import { box, Boxes, HIGH, Parts, pick, random, toneColor, type Item } from "./kit";

function outline(L: number, B: number, grow = 0) {
  const s = new T.Shape(), l = L / 2 + grow, b = B / 2 + grow, bow = B * 1.05;
  s.moveTo(-l + 1.2, -b); s.quadraticCurveTo(-l, -b, -l, -b + 1.4); s.lineTo(-l, b - 1.4); s.quadraticCurveTo(-l, b, -l + 1.2, b); s.lineTo(l - bow, b);
  s.quadraticCurveTo(l - bow * 0.25, b * 0.86, l + 1.5, 0); s.quadraticCurveTo(l - bow * 0.25, -b * 0.86, l - bow, -b); s.closePath(); return s;
}
const slab = (shape: T.Shape, h: number) => new T.ExtrudeGeometry(shape, { depth: h, bevelEnabled: false, curveSegments: 28 }).rotateX(-Math.PI / 2);

/** Thin lines on the water: rings that leave a hull lying still, and the wake of one under way. */
export class Water {
  material: T.ShaderMaterial;
  constructor(into: T.Object3D, L: number, B: number) {
    const w = L + 260, d = B + 110;
    this.material = new T.ShaderMaterial({
      transparent: true, depthWrite: false,
      uniforms: { t: { value: 0 }, speed: { value: 0 }, l: { value: L / 2 }, b: { value: B }, ink: { value: new T.Color() } },
      vertexShader: "varying vec2 p; void main(){ p = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }",
      fragmentShader: `varying vec2 p; uniform float t, speed, l, b; uniform vec3 ink;
        float line(float v, float gap, float w){ float f = abs(fract(v / gap) - .5) * gap; float e = fwidth(v); return (1. - smoothstep(w, w + e * 1.3, f)) * clamp(1.6 - e / gap * 3., 0., 1.); }
        void main(){
          float side = abs(p.y), bow = b * 1.05;
          float half_ = b * .5 * sqrt(max(0., 1. - pow(clamp((p.x - l + bow) / (bow + 1.5), 0., 1.), 2.)));
          float d = l < 2. ? length(p) - 1.2 : p.x > l + 1.5 ? length(vec2(p.x - l - 1.5, side)) : length(vec2(max(-p.x - l, 0.), max(side - half_, 0.)));
          float a = line(d - t * .55, 1.9, .07) * exp(-d * .34) * (1. - speed * .55);
          float back = l - p.x, arm = side - b * .42 - back * .23;
          a += speed * step(0., back) * smoothstep(-13., -2., arm) * (1. - smoothstep(-.4, .6, arm)) * line(arm, 3.1, .08) * exp(-back / (l * 1.5)) * .95;
          float s = -p.x - l;
          a += speed * step(0., s) * (1. - smoothstep(b * .3 + s * .12, b * .5 + s * .17, side)) * line(s + side * side * .035 - t * 5., 6.2, .09) * exp(-s / 42.) * .8;
          gl_FragColor = vec4(ink, clamp(a, 0., 1.) * .34);
          #include <colorspace_fragment>
        }`,
    });
    const m = new T.Mesh(new T.PlaneGeometry(w, d).rotateX(-Math.PI / 2).translate(-60, 0, 0), this.material); m.position.y = 0.08; into.add(m); this.repaint();
  }
  repaint() { toneColor("ink", this.material.uniforms.ink.value as T.Color); }
  set(t: number, speed: number) { this.material.uniforms.t.value = t; this.material.uniforms.speed.value = speed; }
}

export interface Ship { group: T.Group; boxes: Boxes; water: Water; slots: Item[] }
/** `open` names bays that wait for one more box from a crane: [bay, row]. */
export function ship({ L = 96, B = 17.5, bays = 11, ink = 0.05, seed = 7, high = 1, open = [] as [number, number][] } = {}): Ship {
  const r = random(seed), group = new T.Group(), hull = new T.Group(), parts = new Parts(), boxes = new Boxes(), slots: Item[] = []; group.add(hull);
  parts.add(slab(outline(L - 1.6, B - 1.2), 2.6), "hull", 0, -0.3).add(slab(outline(L, B), 3.2), "hull", 0, 2.4);
  const rim = outline(L, B); rim.holes.push(outline(L, B, -0.42)); parts.add(slab(rim, 0.95), "hull", 0, 5.6);
  const step = 7.15, first = -L / 2 + 17.5, wide = Math.floor((B - 2) / 2.5);
  for (let i = 0; i < bays; i++) {
    const x = first + i * step, near = L / 2 - x; if (near < 11) break;
    const rows = near < 16 ? wide - 2 : near < 23 ? wide - 1 : wide, top = Math.round((near < 16 ? 2 : near < 23 ? 3 : 4 + (r() < 0.5 ? 1 : 0)) * high);
    parts.add(box(0.35, 1.1, B - 1.6), "clay", x - step / 2, 6.1);
    for (let k = 0; k < rows; k++) {
      const wait = open.find(([bay, row]) => bay === i && row === k), n = wait ? 4 : Math.max(1, top - (r() < 0.28 ? 1 : 0) - (r() < 0.08 ? 1 : 0));
      for (let y = 0; y < n; y++) boxes.add(x, 5.7 + y * HIGH, (k - (rows - 1) / 2) * 2.5, pick(r, ink), i * 20 + k);
      if (wait) slots.push(boxes.add(x, 5.7 + n * HIGH, (k - (rows - 1) / 2) * 2.5, "ink", i * 20 + k));
    }
  }
  const x = -L / 2 + 9.4, up = (v: number) => 5.7 + (v - 5.7) * high;
  parts.add(box(5.4, 15 * high, B - 3.4), "clay", x, up(13.2)); for (let k = 0; k < 5; k++) parts.add(box(5.7, 0.22, B - 3), "soft", x, up(8.4 + k * 2.6));
  parts.add(box(4.4, 2.2, B + 1.6), "clay", x, up(21.6)).add(box(4.5, 0.75, B + 1.7), "ink", x + 0.06, up(21.9)).add(box(4.9, 0.35, B + 2), "clay", x, up(21.6) + 1.3);
  parts.add(new T.CylinderGeometry(0.16, 0.22, 4, 10), "clay", x, up(21.6) + 3.2).add(box(0.2, 0.2, 4), "clay", x, up(21.6) + 4.2);
  parts.add(box(3.6, 8.5 * high, 5), "clay", -L / 2 + 4.2, up(10.3)).add(box(3.7, 1.5, 5.1), "ink", -L / 2 + 4.2, up(13.6)).add(new T.CylinderGeometry(0.14, 0.22, 5, 10), "clay", L / 2 - 4.4, 8.4);
  parts.build(hull); boxes.build(hull);
  return { group, boxes, slots, water: new Water(group, L, B) };
}
/** A little heave and roll. Barely there, but a ship without it looks nailed down. */
export const rock = (s: Ship, t: number, k = 1) => { const hull = s.group.children[0]; hull.position.y = Math.sin(t * 0.9) * 0.14 * k; hull.rotation.set(Math.sin(t * 0.7) * 0.006 * k, 0, Math.sin(t * 0.55 + 1) * 0.0035 * k); };

export function tug() {
  const group = new T.Group(), hull = new T.Group(); group.add(hull);
  new Parts().add(slab(outline(13, 5), 1.9), "hull", 0, -0.1).add(box(4, 2, 3), "clay", -0.6, 2.8).add(box(4.1, 0.6, 3.1), "ink", -0.6, 3.2).add(new T.CylinderGeometry(0.5, 0.5, 2, 14), "ink", -3.6, 3).build(hull);
  return { group, water: new Water(group, 13, 5) };
}
