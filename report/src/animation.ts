import gsap from "gsap";
import type { AnimFrame, AnimManifest } from "./types";
import { pathToXY } from "./radial";

export type AnimController = {
  play: () => void;
  pause: () => void;
  setSpeed: (s: number) => void;
  seek: (t: number) => void;
  seekEvent: (eventId: string) => void;
  destroy: () => void;
};

export function createAnimation(
  canvas: HTMLCanvasElement,
  manifest: AnimManifest,
  frames: AnimFrame[],
  onTick?: (t: number, frame: AnimFrame | null) => void
): AnimController {
  const ctx = canvas.getContext("2d")!;
  const dpr = window.devicePixelRatio || 1;
  const resize = () => {
    const rect = canvas.getBoundingClientRect();
    canvas.width = rect.width * dpr;
    canvas.height = rect.height * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    rebuild(frameIndex);
  };
  window.addEventListener("resize", resize);

  const live = new Map<string, { x: number; y: number; color: string }>();
  const authorColor = new Map(manifest.authors.map((a) => [a.id, a.color]));
  let frameIndex = 0;

  const draw = () => {
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = "#2a3a50";
    ctx.beginPath();
    ctx.arc(w / 2, h / 2, 6, 0, Math.PI * 2);
    ctx.fill();
    for (const [path, node] of live) {
      ctx.strokeStyle = "#243044";
      ctx.beginPath();
      ctx.moveTo(w / 2, h / 2);
      ctx.lineTo(node.x, node.y);
      ctx.stroke();
      ctx.fillStyle = node.color;
      ctx.beginPath();
      ctx.arc(node.x, node.y, path.includes("…") ? 2.5 : 3.5, 0, Math.PI * 2);
      ctx.fill();
    }
  };

  const rebuild = (i: number) => {
    live.clear();
    const w = canvas.clientWidth || 800;
    const h = canvas.clientHeight || 600;
    const R = Math.min(w, h) * 0.42;
    const end = Math.max(0, Math.min(i, frames.length - 1));
    for (let j = 0; j <= end; j++) {
      const f = frames[j];
      for (const op of f.ops || []) {
        const color = authorColor.get(op.author_id) || "#4e9af5";
        if (op.op === "del") {
          live.delete(op.path);
          continue;
        }
        if (op.op === "ren" && op.old_path) live.delete(op.old_path);
        const xy = pathToXY(op.path, w / 2, h / 2, R);
        live.set(op.path, { ...xy, color });
      }
    }
    frameIndex = end;
    draw();
    const fr = frames[end] ?? null;
    onTick?.(fr?.t ?? 0, fr);
  };

  const rect = canvas.getBoundingClientRect();
  canvas.width = Math.max(rect.width, 1) * dpr;
  canvas.height = Math.max(rect.height, 1) * dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

  const tl = gsap.timeline({ paused: true });
  const duration = Math.max((manifest.duration_ms || 120000) / 1000, 5);
  const step = frames.length > 1 ? duration / (frames.length - 1) : duration;

  frames.forEach((_fr, i) => {
    tl.call(() => rebuild(i), [], i * step);
  });

  if (frames.length) rebuild(0);

  const seekIndex = (i: number) => {
    const clamped = Math.max(0, Math.min(frames.length - 1, i));
    tl.seek(clamped * step, false);
    rebuild(clamped);
  };

  return {
    play: () => tl.play(),
    pause: () => tl.pause(),
    setSpeed: (s: number) => {
      tl.timeScale(s);
    },
    seek: (t: number) => {
      let idx = frames.findIndex((f) => f.t >= t);
      if (idx < 0) idx = frames.length - 1;
      seekIndex(idx);
    },
    seekEvent: (eventId: string) => {
      const ev = manifest.events.find((e) => e.id === eventId);
      if (!ev) return;
      let idx = frames.findIndex((f) => f.t >= ev.t);
      if (idx < 0) idx = frames.length - 1;
      seekIndex(idx);
    },
    destroy: () => {
      tl.kill();
      window.removeEventListener("resize", resize);
    },
  };
}
