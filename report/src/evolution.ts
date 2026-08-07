import gsap from "gsap";
import { squarify, type TreemapRect } from "./treemap";

export type EvoModule = {
  id: string;
  weight: number;
  delta?: number;
  files?: number;
  adds?: number;
  dels?: number;
};

export type EvoFrame = {
  i: number;
  t: number;
  sha: string;
  summary?: string;
  author_id?: string;
  authored_at?: string;
  modules: EvoModule[];
};

export type EvoManifest = {
  animation_version: number;
  kind?: string;
  repo_path?: string;
  t0: number;
  t1: number;
  duration_ms: number;
  keyframe_count?: number;
  events: Array<{
    id: string;
    t: number;
    label: string;
    event_type?: string;
    importance?: number;
    linked_pr_ids?: string[];
  }>;
  pull_requests?: Array<{
    id: string;
    t: number;
    number: number;
    title: string;
    url?: string;
    state?: string;
  }>;
  authors: Array<{ id: string; name: string; color: string }>;
};

export type EvolutionController = {
  play: () => void;
  pause: () => void;
  setSpeed: (s: number) => void;
  seekIndex: (frameIndex: number) => void;
  seekCommitT: (t: number) => void;
  seekEvent: (eventId: string) => void;
  destroy: () => void;
  getFrame: () => EvoFrame | null;
};

const COLORS = [
  "#3d6ea8",
  "#2a9d6e",
  "#7a5fb0",
  "#b8862d",
  "#b54a52",
  "#3d8a84",
  "#c45c1a",
  "#8a5a7a",
];

function colorFor(id: string): string {
  let h = 0;
  for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) >>> 0;
  return COLORS[h % COLORS.length];
}

export function createEvolution(
  svg: SVGSVGElement,
  manifest: EvoManifest,
  frames: EvoFrame[],
  opts: {
    onFrame?: (fr: EvoFrame | null, idx: number) => void;
    onModuleClick?: (modId: string, fr: EvoFrame) => void;
  } = {}
): EvolutionController {
  const NS = "http://www.w3.org/2000/svg";
  let idx = 0;
  let playing = false;
  let speed = 1;
  let timer: number | null = null;
  const rectMap = new Map<string, SVGRectElement>();
  const labelMap = new Map<string, SVGTextElement>();

  const vb = { w: 1000, h: 560 };
  svg.setAttribute("viewBox", `0 0 ${vb.w} ${vb.h}`);
  svg.innerHTML = "";

  // defs glow
  const defs = document.createElementNS(NS, "defs");
  defs.innerHTML = `
    <filter id="glow" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation="3" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  `;
  svg.appendChild(defs);
  const root = document.createElementNS(NS, "g");
  svg.appendChild(root);

  function layout(fr: EvoFrame): TreemapRect[] {
    const items = (fr.modules || [])
      .filter((m) => m.weight > 0)
      .map((m) => ({
        id: m.id,
        weight: m.weight,
        delta: m.delta,
        files: m.files,
        adds: m.adds,
        dels: m.dels,
      }));
    if (!items.length) {
      return [
        {
          id: "(empty)",
          weight: 1,
          x: 8,
          y: 8,
          w: vb.w - 16,
          h: vb.h - 16,
        },
      ];
    }
    return squarify(items, 8, 8, vb.w - 16, vb.h - 16);
  }

  function ensureNode(id: string): { rect: SVGRectElement; label: SVGTextElement } {
    let rect = rectMap.get(id);
    let label = labelMap.get(id);
    if (!rect) {
      rect = document.createElementNS(NS, "rect");
      rect.setAttribute("rx", "10");
      rect.setAttribute("ry", "10");
      rect.style.cursor = "pointer";
      rect.dataset.mod = id;
      rect.addEventListener("click", () => {
        const fr = frames[idx];
        if (fr) opts.onModuleClick?.(id, fr);
      });
      rect.addEventListener("mouseenter", () => {
        rect!.setAttribute("filter", "url(#glow)");
        rect!.setAttribute("stroke", "#eef2f7");
        rect!.setAttribute("stroke-width", "2");
      });
      rect.addEventListener("mouseleave", () => {
        rect!.removeAttribute("filter");
        rect!.setAttribute("stroke", "rgba(0,0,0,0.35)");
        rect!.setAttribute("stroke-width", "1");
      });
      root.appendChild(rect);
      rectMap.set(id, rect);
    }
    if (!label) {
      label = document.createElementNS(NS, "text");
      label.setAttribute("fill", "#eef2f7");
      label.setAttribute("font-size", "14");
      label.setAttribute("font-family", "Instrument Sans, system-ui, sans-serif");
      label.setAttribute("font-weight", "600");
      label.setAttribute("pointer-events", "none");
      root.appendChild(label);
      labelMap.set(id, label);
    }
    return { rect, label };
  }

  function render(fr: EvoFrame, animate: boolean) {
    const rects = layout(fr);
    const live = new Set(rects.map((r) => r.id));
    // remove gone
    for (const [id, el] of rectMap) {
      if (!live.has(id)) {
        gsap.to(el, {
          opacity: 0,
          duration: animate ? 0.25 / speed : 0,
          onComplete: () => el.remove(),
        });
        rectMap.delete(id);
        const lab = labelMap.get(id);
        if (lab) {
          lab.remove();
          labelMap.delete(id);
        }
      }
    }
    for (const r of rects) {
      const { rect, label } = ensureNode(r.id);
      const hot = (r.delta || 0) > 0;
      const fill = colorFor(r.id);
      rect.setAttribute("fill", fill);
      rect.setAttribute("stroke", "rgba(0,0,0,0.35)");
      rect.setAttribute("opacity", hot ? "0.95" : "0.72");
      const target = { x: r.x, y: r.y, width: Math.max(r.w, 1), height: Math.max(r.h, 1) };
      if (animate) {
        gsap.to(rect, {
          attr: target,
          duration: 0.45 / speed,
          ease: "power2.out",
        });
      } else {
        rect.setAttribute("x", String(target.x));
        rect.setAttribute("y", String(target.y));
        rect.setAttribute("width", String(target.width));
        rect.setAttribute("height", String(target.height));
      }
      const showLabel = r.w > 70 && r.h > 36;
      label.textContent = showLabel ? r.id : "";
      const lx = r.x + 10;
      const ly = r.y + 22;
      if (animate) {
        gsap.to(label, { attr: { x: lx, y: ly }, duration: 0.45 / speed, ease: "power2.out" });
      } else {
        label.setAttribute("x", String(lx));
        label.setAttribute("y", String(ly));
      }
      // secondary line for delta
      if (showLabel && (r.delta || 0) > 0) {
        label.textContent = `${r.id}  +${Math.round(r.delta || 0)}`;
      }
    }
    opts.onFrame?.(fr, idx);
  }

  function seekIndex(frameIndex: number, animate = true) {
    if (!frames.length) return;
    idx = Math.max(0, Math.min(frames.length - 1, frameIndex));
    render(frames[idx], animate);
  }

  function tick() {
    if (!playing) return;
    if (idx >= frames.length - 1) {
      playing = false;
      timer = null;
      return;
    }
    seekIndex(idx + 1, true);
    const step = Math.max(40, (manifest.duration_ms || 12000) / Math.max(frames.length, 1) / speed);
    timer = window.setTimeout(tick, step);
  }

  // initial
  if (frames.length) seekIndex(0, false);

  return {
    play: () => {
      if (playing) return;
      playing = true;
      if (idx >= frames.length - 1) seekIndex(0, false);
      tick();
    },
    pause: () => {
      playing = false;
      if (timer != null) {
        clearTimeout(timer);
        timer = null;
      }
    },
    setSpeed: (s: number) => {
      speed = Math.max(0.25, s);
    },
    seekIndex: (i: number) => seekIndex(i, true),
    seekCommitT: (t: number) => {
      let best = 0;
      for (let i = 0; i < frames.length; i++) {
        if (frames[i].t <= t) best = i;
        else break;
      }
      seekIndex(best, true);
    },
    seekEvent: (eventId: string) => {
      const ev = manifest.events.find((e) => e.id === eventId);
      if (!ev) return;
      let best = 0;
      for (let i = 0; i < frames.length; i++) {
        if (frames[i].t <= ev.t) best = i;
        else break;
      }
      seekIndex(best, true);
    },
    destroy: () => {
      playing = false;
      if (timer != null) clearTimeout(timer);
      svg.innerHTML = "";
      rectMap.clear();
      labelMap.clear();
    },
    getFrame: () => frames[idx] || null,
  };
}
