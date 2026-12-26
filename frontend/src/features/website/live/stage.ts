/** One canvas: the light, the camera, the pointer, and the good sense to stop when nobody is looking. */
import * as T from "three";
import { groundColor, repaint, setTheme, type Boxes } from "./kit";
import { away, stack } from "./others";
import { port } from "./port";
import type { Water } from "./ship";

export interface Play {
  /** Boxes that answer to the pointer, and those that only ride along. */
  boxes: Boxes[]; moving: Boxes[]; waters: Water[];
  view: { dir: [number, number, number]; at: [number, number, number]; width: number; sway: number; turn: number };
  at(time: number): void;
}
export type SceneName = "port" | "stack" | "away";
export interface Stage { run(on: boolean): void; stop(): void }
const PLAYS = { port, stack, away };
const isDark = () => document.documentElement.classList.contains("dark");

/** `size` and `focus` describe the still picture, so that the live one covers it exactly. `slow` is called on a machine that cannot keep up. */
export function start(canvas: HTMLCanvasElement, name: SceneName, size: readonly [number, number], focus: [number, number], on: { ready(): void; slow(): void }): Stage {
  const small = Math.min(screen.width, screen.height) < 700, renderer = new T.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = T.PCFShadowMap;
  setTheme(isDark()); repaint();
  const scene = new T.Scene(), root = new T.Group(), play = PLAYS[name](root), { view } = play, at = new T.Vector3(...view.at); scene.add(root);
  const floor = new T.Mesh(new T.PlaneGeometry(3000, 3000).rotateX(-Math.PI / 2), new T.MeshLambertMaterial({ color: groundColor() })); floor.receiveShadow = true; scene.add(floor);

  // One sun, and a few weak suns from around the sky for the soft dark where things meet. Together they light the open
  // ground to exactly the colour of the page, whatever their number.
  const lamp = (dir: T.Vector3, map: number, blur: number) => {
    const l = new T.DirectionalLight(0xffffff, 1), e = view.width * 0.62; l.castShadow = true; l.shadow.mapSize.set(map, map); l.shadow.radius = blur; l.shadow.bias = -0.0008; l.shadow.normalBias = view.width / 900;
    Object.assign(l.shadow.camera, { left: -e, right: e, top: e, bottom: -e, near: 1, far: 900 }); l.position.copy(at).addScaledVector(dir.normalize(), 400); l.target.position.copy(at); scene.add(l, l.target); return { l, up: dir.y };
  };
  const sky = Array.from({ length: small ? 3 : 4 }, (_, i, all = small ? 3 : 4) => { const a = (i / all) * Math.PI * 2 + 0.5; return lamp(new T.Vector3(Math.cos(a), i % 2 ? 1.5 : 0.95, Math.sin(a)), small ? 512 : 1024, 5); });
  const sun = lamp(new T.Vector3(-0.5, 1, 0.62), small ? 1024 : 2048, small ? 2 : 3), air = new T.AmbientLight(); scene.add(air);
  const share = [0.36, 0.37, 0.385], soft = [0.27, 0.268, 0.262]; // red, green, blue: shadows come out a little warm
  const rgb = (f: (c: number) => number) => new T.Color().setRGB(f(0), f(1), f(2));
  air.color = rgb((c) => soft[c] * Math.PI); for (const s of sky) s.l.color = rgb((c) => ((0.73 - share[c]) * Math.PI) / sky.length / s.up); sun.l.color = rgb((c) => ((1 - soft[c] - (0.73 - share[c])) * Math.PI) / sun.up);
  for (const s of sky) s.l.shadow.autoUpdate = false;

  // What to do without, one step at a time, on a machine that is short of breath. Only after the last does it give up.
  let level = 0;
  const lighter = () => {
    level++;
    if (level === 1) ratio = Math.min(ratio, 1);
    else if (level === 2) { for (const s of sky) s.l.castShadow = false; }
    else if (level === 3) { sun.l.shadow.mapSize.set(512, 512); sun.l.shadow.map?.dispose(); sun.l.shadow.map = null; ratio = Math.min(ratio, 0.7); }
    else if (level === 4) { sun.l.castShadow = false; ratio = 0.5; }
    else return false;
    fit(); return true;
  };

  const camera = new T.OrthographicCamera(-1, 1, 1, -1, 1, 1100), base = new T.Vector3(...view.dir).normalize();
  let ratio = Math.min(devicePixelRatio, small ? 2 : 1.5);
  const fit = () => {
    const w = canvas.clientWidth, h = canvas.clientHeight; if (!w || !h) return;
    renderer.setPixelRatio(ratio); renderer.setSize(w, h, false);
    // The same sum as object-fit: cover with an object-position.
    const [W, H] = size, k = Math.max(w / W, h / H), unit = view.width / (W * k), left = (W * k - w) * focus[0], top = (H * k - h) * focus[1], full = (view.width * H) / W;
    camera.left = -view.width / 2 + left * unit; camera.right = camera.left + w * unit; camera.top = full / 2 - top * unit; camera.bottom = camera.top - h * unit; camera.updateProjectionMatrix();
  };

  let turn = 0, tilt = 0, wantTurn = 0, wantTilt = 0, leanX = 0, leanY = 0, held: { x: number; y: number; turn: number; tilt: number; moved: boolean } | null = null, pointer: T.Vector2 | null = null, over: { boxes: Boxes; id: number } | null = null;
  const clamp = (v: number, m: number) => Math.max(-m, Math.min(m, v)), ray = new T.Raycaster();
  const find = () => { if (!pointer) return null; ray.setFromCamera(pointer, camera); const hit = ray.intersectObjects(play.boxes.map((b) => b.block), false)[0]; return hit?.instanceId == null ? null : { boxes: hit.object.userData.boxes as Boxes, id: hit.instanceId }; };
  const place = (e: PointerEvent) => { const r = canvas.getBoundingClientRect(); return new T.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, 1 - ((e.clientY - r.top) / r.height) * 2); };
  const look = (e: PointerEvent) => { if (e.pointerType !== "mouse") return; const p = place(e); leanX = clamp(p.x, 1); leanY = clamp(p.y, 1); };
  const move = (e: PointerEvent) => {
    if (held) { const dx = e.clientX - held.x, dy = e.clientY - held.y; if (Math.hypot(dx, dy) > 5) held.moved = true; wantTurn = clamp(held.turn - dx * 0.0032, view.turn); if (e.pointerType === "mouse") wantTilt = clamp(held.tilt + dy * 0.0022, 0.24); pointer = null; } else if (e.pointerType === "mouse") pointer = place(e);
  };
  const down = (e: PointerEvent) => { held = { x: e.clientX, y: e.clientY, turn: wantTurn, tilt: wantTilt, moved: false }; canvas.setPointerCapture(e.pointerId); };
  const up = (e: PointerEvent) => { if (held && !held.moved) { pointer = place(e); const hit = find(); if (hit) hit.boxes.press(hit.id); if (e.pointerType !== "mouse") pointer = null; } held = null; };
  const leave = () => { pointer = null; }, drop = () => { held = null; pointer = null; };
  canvas.addEventListener("pointermove", move); canvas.addEventListener("pointerdown", down); canvas.addEventListener("pointerup", up); canvas.addEventListener("pointercancel", drop); canvas.addEventListener("pointerleave", leave); window.addEventListener("pointermove", look, { passive: true });

  let frame = 0, last = 0, time = 0, drawn = 0, spent = 0, counted = 0, going = false, told = false, stuck = 0;
  const draw = (dt: number) => {
    time += dt; play.at(time);
    const ease = Math.min(1, dt * 5); turn += (wantTurn + leanX * 0.05 + Math.sin(time * 0.21) * view.sway - turn) * ease; tilt += (wantTilt + leanY * -0.025 - tilt) * ease;
    const flat = Math.hypot(base.x, base.z), a = Math.atan2(base.x, base.z) + turn, e = Math.min(1.45, Math.max(0.2, Math.atan2(base.y, flat) + tilt));
    camera.position.set(Math.sin(a) * Math.cos(e), Math.sin(e), Math.cos(a) * Math.cos(e)).multiplyScalar(450).add(at); camera.lookAt(at); camera.updateMatrixWorld();
    if (drawn % 3 === 0) { const hit = held ? null : find(); if (hit?.boxes !== over?.boxes || hit?.id !== over?.id) { over?.boxes.point(null); hit?.boxes.point(hit.id); over = hit; canvas.style.cursor = hit ? "pointer" : ""; } }
    for (const b of play.boxes) b.update(dt); for (const b of play.moving) b.update(dt);
    if (drawn < 2) for (const s of sky) s.l.shadow.needsUpdate = true; else if (level < 2) sky[drawn % sky.length].l.shadow.needsUpdate = true; // the weak ones take turns
    renderer.render(scene, camera); drawn++;
  };
  const tick = (now: number) => {
    if (!going) return; frame = requestAnimationFrame(tick);
    const gap = now - last; last = now; draw(Math.min(0.05, gap / 1000));
    if (drawn > 1 && !told) { told = true; on.ready(); }
    // The first frames compile things, and one long gap is somebody else's work. Neither says how fast this machine is.
    if (drawn > 12 && gap < 700) { spent += gap; counted++; stuck = 0; }
    // Unless every frame is like that: then there is no graphics card, and a still picture is kinder than a stutter.
    else if (gap >= 700 && gap < 8000 && ++stuck > 3 && !import.meta.env.DEV) return on.slow();
    if (counted >= 40 || (spent > 2200 && counted > 5)) { const mean = spent / counted; spent = counted = 0; if (mean > 34 && !lighter() && mean > 140) on.slow(); }
  };
  const recolour = () => { setTheme(isDark()); repaint(); floor.material.color.copy(groundColor()); for (const b of [...play.boxes, ...play.moving]) b.repaint(); for (const w of play.waters) w.repaint(); if (!going) draw(0); };
  const theme = new MutationObserver(recolour); theme.observe(document.documentElement, { attributeFilter: ["class"] });
  const sized = new ResizeObserver(() => { fit(); if (drawn) draw(0); }); sized.observe(canvas); fit();
  if (import.meta.env.DEV) Object.assign(canvas, { seek: (t: number) => { going = false; cancelAnimationFrame(frame); time = t; turn = tilt = 0; drawn = 0; draw(0); draw(0); return canvas.toDataURL("image/png"); } });
  return {
    run(yes) { if (yes === going) return; going = yes; cancelAnimationFrame(frame); if (yes) { last = performance.now(); frame = requestAnimationFrame(tick); } },
    stop() {
      going = false; cancelAnimationFrame(frame); theme.disconnect(); sized.disconnect(); window.removeEventListener("pointermove", look);
      canvas.removeEventListener("pointermove", move); canvas.removeEventListener("pointerdown", down); canvas.removeEventListener("pointerup", up); canvas.removeEventListener("pointercancel", drop); canvas.removeEventListener("pointerleave", leave); renderer.dispose();
    },
  };
}
