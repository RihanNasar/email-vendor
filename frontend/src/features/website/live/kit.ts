/** White clay: the colours, the container, and a way to build many parts cheaply. */
import * as T from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

export type Tone = "clay" | "soft" | "ink" | "red" | "plate" | "hull";
export type Random = () => number;
export const random = (seed: number): Random => () => { seed = (Math.imul(seed ^ (seed >>> 15), 1 | seed) + 0x6d2b79f5) | 0; return ((seed ^ (seed >>> 14)) >>> 0) / 4294967296; };
export const smooth = (a: number, b: number, x: number) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * t * (t * (t * 6 - 15) + 10); };

/** The website's ground, `--ground` of `.site` in index.css. Everything is lighter or darker than it by a factor. */
const GROUND = { light: new T.Color("rgb(248,247,244)"), dark: new T.Color("rgb(24,23,21)") };
const TONES: Record<"light" | "dark", Record<Tone, number | [number, number, number]>> = {
  light: { clay: 1.08, soft: 0.96, ink: 0.05, plate: 0.985, hull: 1.08, red: [0.5, 0.085, 0.045] },
  dark: { clay: 7, soft: 5.4, ink: 34, plate: 1.25, hull: 5.8, red: [26, 8.5, 5.2] },
};
let theme: "light" | "dark" = "light";
export const setTheme = (dark: boolean) => { theme = dark ? "dark" : "light"; };
export const groundColor = () => GROUND[theme];
export function toneColor(tone: Tone, to = new T.Color()) {
  const v = TONES[theme][tone]; to.copy(GROUND[theme]);
  return typeof v === "number" ? to.multiplyScalar(v) : to.setRGB(to.r * v[0], to.g * v[1], to.b * v[2]);
}

const materials = new Map<Tone, T.MeshLambertMaterial>();
const material = (tone: Tone) => { let m = materials.get(tone); if (!m) materials.set(tone, (m = new T.MeshLambertMaterial({ side: T.DoubleSide, color: toneColor(tone) }))); return m; };
export const repaint = () => materials.forEach((m, tone) => toneColor(tone, m.color));

const plain = (g: T.BufferGeometry) => { const out = g.index ? g.toNonIndexed() : g; out.deleteAttribute("uv"); return out; };
export const box = (w: number, h: number, d: number) => new T.BoxGeometry(w, h, d);

/** Collects still parts and joins those of one colour, so a crane is two draw calls and not eighty. */
export class Parts {
  private by = new Map<Tone, T.BufferGeometry[]>();
  add(g: T.BufferGeometry, tone: Tone, x = 0, y = 0, z = 0, turn?: T.Quaternion) {
    const part = plain(g).applyMatrix4(new T.Matrix4().compose(new T.Vector3(x, y, z), turn ?? new T.Quaternion(), new T.Vector3(1, 1, 1)));
    this.by.set(tone, [...(this.by.get(tone) ?? []), part]); return this;
  }
  bar(from: [number, number, number], to: [number, number, number], w: number, tone: Tone = "clay") {
    const a = new T.Vector3(...from), b = new T.Vector3(...to), d = b.clone().sub(a), mid = a.add(b).multiplyScalar(0.5);
    return this.add(box(w, d.length(), w), tone, mid.x, mid.y, mid.z, new T.Quaternion().setFromUnitVectors(new T.Vector3(0, 1, 0), d.normalize()));
  }
  build(into: T.Object3D) { this.by.forEach((list, tone) => { const m = new T.Mesh(mergeGeometries(list), material(tone)); m.castShadow = tone !== "plate"; m.receiveShadow = true; into.add(m); }); return into; }
}

export const LONG = 6.06, HIGH = 2.6, WIDE = 2.4;
/** Ribbed on three sides. The fourth is never seen, because nobody can walk around the back. */
function containerShape() {
  const rib = 0.075, line: [number, number][] = [], n = 18, p = LONG / n, m = 7, q = WIDE / m;
  for (let i = m - 1; i >= 0; i--) { const z = -WIDE / 2 + i * q; line.push([-LONG / 2, z + q * 0.8], [-LONG / 2 + rib, z + q * 0.62], [-LONG / 2 + rib, z + q * 0.3], [-LONG / 2, z + q * 0.12]); }
  line.reverse(); line.unshift([-LONG / 2, -WIDE / 2]); line.push([-LONG / 2, WIDE / 2]);
  for (let i = 0; i < n; i++) { const x = -LONG / 2 + i * p; line.push([x + p * 0.12, WIDE / 2], [x + p * 0.3, WIDE / 2 - rib], [x + p * 0.62, WIDE / 2 - rib], [x + p * 0.8, WIDE / 2]); }
  line.push([LONG / 2, WIDE / 2]);
  for (let i = m - 1; i >= 0; i--) { const z = -WIDE / 2 + i * q; line.push([LONG / 2, z + q * 0.8], [LONG / 2 - rib, z + q * 0.62], [LONG / 2 - rib, z + q * 0.3], [LONG / 2, z + q * 0.12]); }
  line.push([LONG / 2, -WIDE / 2], [-LONG / 2, -WIDE / 2]);
  const h = 1.17, v: number[] = [];
  for (let i = 0; i + 1 < line.length; i++) { const [ax, az] = line[i], [bx, bz] = line[i + 1]; v.push(ax, -h, az, bx, -h, bz, bx, h, bz, ax, -h, az, bx, h, bz, ax, h, az); }
  const side = new T.BufferGeometry(); side.setAttribute("position", new T.Float32BufferAttribute(v, 3)); side.computeVertexNormals();
  const cap = () => plain(box(LONG + 0.02, 0.11, WIDE + 0.02));
  return mergeGeometries([side, cap().translate(0, 1.22, 0), cap().translate(0, -1.22, 0)]);
}
let container: T.BufferGeometry | undefined;
const white = new T.MeshLambertMaterial({ side: T.DoubleSide });
const unseen = new T.MeshBasicMaterial({ colorWrite: false, depthWrite: false });

export interface Item { x: number; y: number; z: number; tone: Tone; column: number; lift: number; to: number; out: number; shown: boolean; dirty: boolean }
/** Many containers in one draw call. Each can still be lifted, painted, pulled out or hidden. */
export class Boxes {
  items: Item[] = [];
  mesh!: T.InstancedMesh;
  /** Plain blocks just inside them, so the ribs stay out of their own shade: they throw the shadows and feel the pointer, for a twentieth of the work. */
  block!: T.InstancedMesh;
  add(x: number, y: number, z: number, tone: Tone, column = -1) { const it: Item = { x, y: y + 1.28, z, tone, column, lift: 0, to: 0, out: 0, shown: true, dirty: true }; this.items.push(it); return it; }
  build(into: T.Object3D) {
    container ??= containerShape();
    this.mesh = new T.InstancedMesh(container, white, this.items.length); this.block = new T.InstancedMesh(box(LONG - 0.2, 2.5, WIDE - 0.2), unseen, this.items.length);
    this.block.instanceMatrix = this.mesh.instanceMatrix; this.mesh.receiveShadow = true; this.block.castShadow = true;
    for (const m of [this.mesh, this.block]) { m.frustumCulled = false; into.add(m); }
    this.block.userData.boxes = this; this.repaint(); this.update(0); this.block.computeBoundingSphere(); return this;
  }
  repaint() { const c = new T.Color(); this.items.forEach((it, i) => this.mesh.setColorAt(i, toneColor(it.tone, c))); this.mesh.instanceColor!.needsUpdate = true; }
  update(dt: number) {
    const m = new T.Matrix4(); let any = false;
    this.items.forEach((it, i) => {
      if (Math.abs(it.to - it.lift) > 0.002) { it.lift += (it.to - it.lift) * Math.min(1, dt * 9); it.dirty = true; }
      if (!it.dirty) return;
      const s = it.shown ? 1 : 0; m.makeScale(s, s, s).setPosition(it.x, it.y + it.lift, it.z + it.out); this.mesh.setMatrixAt(i, m); it.dirty = false; any = true;
    });
    if (any) this.mesh.instanceMatrix.needsUpdate = true;
  }
  /** The one you point at rises, and takes what stands on it along. */
  point(id: number | null) { const at = id == null ? null : this.items[id]; for (const it of this.items) it.to = at && it.column === at.column && it.y >= at.y - 0.01 ? 1.3 : 0; }
  press(id: number) { const it = this.items[id]; if (it.tone === "red") return; it.tone = it.tone === "ink" ? "clay" : "ink"; it.lift += 1.6; it.dirty = true; this.repaint(); }
}
export const pick = (r: Random, ink = 0.05): Tone => { const v = r(); return v < ink ? "ink" : v < 0.34 ? "soft" : "clay"; };
