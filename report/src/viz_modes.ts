/**
 * Multiple hierarchy-aware visualization modes for module evolution.
 * Primary: co-change force graph + temporal heatmap (+ dual).
 */

import { mountGraphCanvas } from "./graph_canvas";
import { squarify, type TreemapItem } from "./treemap";
import type { EvoFrame, EvoManifest } from "./evolution";

export type VizModeId =
  | "force_modules"
  | "heatmap"
  | "dual"
  | "hierarchy_treemap"
  | "sunburst"
  | "icicle";

export const VIZ_PRIMARY: VizModeId[] = ["force_modules", "heatmap", "dual"];

export const VIZ_CATALOG: Array<{
  id: VizModeId;
  title: string;
  blurb: string;
  pros: string;
  primary?: boolean;
}> = [
  {
    id: "force_modules",
    title: "共变关系图",
    blurb: "模块力导向图；边=同帧共变。支持缩放、平移、邻域聚焦。",
    pros: "看耦合 · 交互探索",
    primary: true,
  },
  {
    id: "heatmap",
    title: "时间 × 模块热力",
    blurb: "横轴时间帧，纵轴模块，颜色=churn。点击定位时刻。",
    pros: "看演化节奏 · 无需播放",
    primary: true,
  },
  {
    id: "dual",
    title: "双栏联动",
    blurb: "左共变图 + 右热力图，选择双向同步。",
    pros: "结构 + 时间同时看",
    primary: true,
  },
  {
    id: "hierarchy_treemap",
    title: "层级 Treemap",
    blurb: "目录嵌套矩形，父模块包住子模块，面积=累计变更。",
    pros: "层级清晰 · 目录热度",
  },
  {
    id: "sunburst",
    title: "旭日图 Sunburst",
    blurb: "同心圆环表示目录深度，外圈是更深路径。",
    pros: "径向层级",
  },
  {
    id: "icicle",
    title: "冰柱图 Icicle",
    blurb: "横向层级条：左根右叶，宽度=变更量。",
    pros: "路径对齐",
  },
];

export type HierarchyNode = {
  name: string;
  path: string;
  value: number;
  children?: HierarchyNode[];
};

function modulesToHierarchy(mods: Array<{ id: string; weight: number; delta?: number }>): HierarchyNode {
  const root: HierarchyNode = { name: "root", path: "", value: 0, children: [] };

  function ensure(parts: string[], weight: number, full: string) {
    let node = root;
    let acc = "";
    for (let i = 0; i < parts.length; i++) {
      const p = parts[i];
      acc = acc ? `${acc}/${p}` : p;
      if (!node.children) node.children = [];
      let child = node.children.find((c) => c.name === p);
      if (!child) {
        child = { name: p, path: acc, value: 0, children: [] };
        node.children.push(child);
      }
      node = child;
      if (i === parts.length - 1) {
        node.value += weight;
        node.path = full;
      }
    }
  }

  for (const m of mods) {
    const parts = m.id.split("/").filter(Boolean);
    if (!parts.length) continue;
    ensure(parts, Math.max(m.weight, 0.01), m.id);
  }

  function rollup(n: HierarchyNode): number {
    if (n.children?.length) {
      n.value = n.children.reduce((s, c) => s + rollup(c), 0) || n.value;
    }
    return n.value;
  }
  rollup(root);
  return root;
}

function flattenLeaves(n: HierarchyNode, out: TreemapItem[] = []): TreemapItem[] {
  if (!n.children?.length) {
    if (n.path) out.push({ id: n.path, weight: n.value });
    return out;
  }
  for (const c of n.children) flattenLeaves(c, out);
  return out;
}

function color(id: string): string {
  const palette = [
    "#3d6ea8",
    "#2a9d6e",
    "#7a5fb0",
    "#b8862d",
    "#b54a52",
    "#3d8a84",
    "#c45c1a",
    "#5c7cfa",
  ];
  let h = 0;
  for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) >>> 0;
  return palette[h % palette.length];
}

export type VizHandlers = {
  onSelectPath?: (path: string) => void;
  onSeekFrame?: (frameIndex: number) => void;
  selectedPath?: string | null;
  globalCochange?: {
    nodes: Array<{
      id: string;
      label?: string;
      path?: string;
      degree?: number;
      color?: string;
      layer?: string;
    }>;
    edges: Array<{ source: string; target: string; weight?: number }>;
  } | null;
};

export function renderVizMode(
  container: HTMLElement,
  mode: VizModeId,
  frame: EvoFrame | null,
  frames: EvoFrame[],
  manifest: EvoManifest | null,
  handlers: VizHandlers = {}
): void {
  container.innerHTML = "";
  if (!frame && mode !== "heatmap" && mode !== "dual" && mode !== "force_modules") {
    container.innerHTML = `<div class="viz-empty">暂无帧数据</div>`;
    return;
  }

  if (mode === "heatmap") {
    renderHeatmap(container, frames, handlers);
    return;
  }
  if (mode === "dual") {
    const split = document.createElement("div");
    split.className = "viz-dual";
    const left = document.createElement("div");
    left.className = "viz-dual-pane";
    const right = document.createElement("div");
    right.className = "viz-dual-pane";
    split.appendChild(left);
    split.appendChild(right);
    container.appendChild(split);
    renderForce(left, frame, handlers);
    renderHeatmap(right, frames, handlers);
    return;
  }
  if (mode === "force_modules") {
    renderForce(container, frame, handlers);
    return;
  }
  if (!frame) {
    container.innerHTML = `<div class="viz-empty">暂无帧数据</div>`;
    return;
  }
  if (mode === "sunburst") {
    renderSunburst(container, frame, handlers);
    return;
  }
  if (mode === "icicle") {
    renderIcicle(container, frame, handlers);
    return;
  }
  renderHierarchyTreemap(container, frame, handlers);
}

function renderHierarchyTreemap(
  el: HTMLElement,
  frame: EvoFrame,
  handlers: VizHandlers
) {
  const wrap = document.createElement("div");
  wrap.className = "viz-canvas-wrap";
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 1000 520");
  svg.classList.add("viz-svg");
  const tree = modulesToHierarchy(frame.modules || []);
  // nested: layout top-level then recurse
  function paint(
    node: HierarchyNode,
    x: number,
    y: number,
    w: number,
    h: number,
    depth: number
  ) {
    if (w < 2 || h < 2) return;
    if (!node.children?.length) {
      const r = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      r.setAttribute("x", String(x + 1));
      r.setAttribute("y", String(y + 1));
      r.setAttribute("width", String(Math.max(w - 2, 0)));
      r.setAttribute("height", String(Math.max(h - 2, 0)));
      r.setAttribute("rx", "6");
      r.setAttribute("fill", color(node.path || node.name));
      r.setAttribute("opacity", String(0.55 + Math.min(depth, 4) * 0.08));
      r.style.cursor = "pointer";
      r.addEventListener("click", () => handlers.onSelectPath?.(node.path));
      svg.appendChild(r);
      if (w > 56 && h > 28) {
        const t = document.createElementNS("http://www.w3.org/2000/svg", "text");
        t.setAttribute("x", String(x + 8));
        t.setAttribute("y", String(y + 18));
        t.setAttribute("fill", "#eef2f7");
        t.setAttribute("font-size", depth === 0 ? "13" : "11");
        t.setAttribute("font-weight", "600");
        t.textContent = node.name;
        svg.appendChild(t);
      }
      return;
    }
    // header bar for parent
    if (depth > 0 && h > 22) {
      const head = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      head.setAttribute("x", String(x));
      head.setAttribute("y", String(y));
      head.setAttribute("width", String(w));
      head.setAttribute("height", "18");
      head.setAttribute("fill", "rgba(255,255,255,0.06)");
      svg.appendChild(head);
      const t = document.createElementNS("http://www.w3.org/2000/svg", "text");
      t.setAttribute("x", String(x + 6));
      t.setAttribute("y", String(y + 13));
      t.setAttribute("fill", "#a8b3c4");
      t.setAttribute("font-size", "10");
      t.textContent = node.name;
      svg.appendChild(t);
      y += 18;
      h -= 18;
    }
    const items = node.children.map((c) => ({
      id: c.path || c.name,
      weight: Math.max(c.value, 0.01),
      _n: c,
    }));
    const rects = squarify(
      items.map(({ id, weight }) => ({ id, weight })),
      x,
      y,
      w,
      h
    );
    const byId = new Map(items.map((i) => [i.id, i._n]));
    for (const r of rects) {
      const child = byId.get(r.id);
      if (child) paint(child, r.x, r.y, r.w, r.h, depth + 1);
    }
  }
  paint(tree, 4, 4, 992, 512, 0);
  wrap.appendChild(svg);
  el.appendChild(wrap);
}

function renderSunburst(el: HTMLElement, frame: EvoFrame, handlers: VizHandlers) {
  const wrap = document.createElement("div");
  wrap.className = "viz-canvas-wrap";
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 640 640");
  const cx = 320;
  const cy = 320;
  const tree = modulesToHierarchy(frame.modules || []);
  type Arc = { path: string; name: string; a0: number; a1: number; r0: number; r1: number };
  const arcs: Arc[] = [];

  function walk(node: HierarchyNode, a0: number, a1: number, depth: number) {
    const r0 = 40 + depth * 52;
    const r1 = r0 + 50;
    if (depth > 0) {
      arcs.push({
        path: node.path || node.name,
        name: node.name,
        a0,
        a1,
        r0,
        r1,
      });
    }
    if (!node.children?.length) return;
    const total = node.children.reduce((s, c) => s + c.value, 0) || 1;
    let a = a0;
    for (const c of node.children) {
      const span = ((a1 - a0) * c.value) / total;
      walk(c, a, a + span, depth + 1);
      a += span;
    }
  }
  walk(tree, 0, Math.PI * 2, 0);

  function polar(r: number, a: number) {
    return [cx + r * Math.cos(a - Math.PI / 2), cy + r * Math.sin(a - Math.PI / 2)];
  }
  function arcPath(a0: number, a1: number, r0: number, r1: number) {
    const large = a1 - a0 > Math.PI ? 1 : 0;
    const [x0, y0] = polar(r1, a0);
    const [x1, y1] = polar(r1, a1);
    const [x2, y2] = polar(r0, a1);
    const [x3, y3] = polar(r0, a0);
    return `M ${x0} ${y0} A ${r1} ${r1} 0 ${large} 1 ${x1} ${y1} L ${x2} ${y2} A ${r0} ${r0} 0 ${large} 0 ${x3} ${y3} Z`;
  }

  for (const a of arcs) {
    if (a.a1 - a.a0 < 0.01) continue;
    const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
    p.setAttribute("d", arcPath(a.a0, a.a1, a.r0, a.r1));
    p.setAttribute("fill", color(a.path));
    p.setAttribute("stroke", "rgba(0,0,0,0.35)");
    p.setAttribute("stroke-width", "1");
    p.style.cursor = "pointer";
    p.addEventListener("click", () => handlers.onSelectPath?.(a.path));
    const title = document.createElementNS("http://www.w3.org/2000/svg", "title");
    title.textContent = a.path;
    p.appendChild(title);
    svg.appendChild(p);
  }
  const hub = document.createElementNS("http://www.w3.org/2000/svg", "circle");
  hub.setAttribute("cx", String(cx));
  hub.setAttribute("cy", String(cy));
  hub.setAttribute("r", "36");
  hub.setAttribute("fill", "#121820");
  hub.setAttribute("stroke", "#273041");
  svg.appendChild(hub);
  wrap.appendChild(svg);
  el.appendChild(wrap);
}

function renderIcicle(el: HTMLElement, frame: EvoFrame, handlers: VizHandlers) {
  const wrap = document.createElement("div");
  wrap.className = "viz-canvas-wrap";
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 1000 520");
  const tree = modulesToHierarchy(frame.modules || []);
  const maxDepth = 4;

  function depthOf(n: HierarchyNode, d = 0): number {
    if (!n.children?.length) return d;
    return Math.max(...n.children.map((c) => depthOf(c, d + 1)));
  }
  const D = Math.min(maxDepth, Math.max(1, depthOf(tree)));
  const colW = 1000 / (D + 1);

  function paint(node: HierarchyNode, depth: number, y: number, h: number) {
    if (h < 1) return;
    const x = depth * colW;
    const r = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    r.setAttribute("x", String(x + 2));
    r.setAttribute("y", String(y + 1));
    r.setAttribute("width", String(colW - 4));
    r.setAttribute("height", String(Math.max(h - 2, 0)));
    r.setAttribute("rx", "6");
    r.setAttribute("fill", color(node.path || node.name));
    r.style.cursor = "pointer";
    r.addEventListener("click", () => handlers.onSelectPath?.(node.path || node.name));
    svg.appendChild(r);
    if (h > 16) {
      const t = document.createElementNS("http://www.w3.org/2000/svg", "text");
      t.setAttribute("x", String(x + 10));
      t.setAttribute("y", String(y + Math.min(18, h / 2 + 4)));
      t.setAttribute("fill", "#eef2f7");
      t.setAttribute("font-size", "11");
      t.textContent = node.name;
      svg.appendChild(t);
    }
    if (!node.children?.length) return;
    const total = node.children.reduce((s, c) => s + c.value, 0) || 1;
    let cy = y;
    for (const c of node.children) {
      const ch = (h * c.value) / total;
      paint(c, depth + 1, cy, ch);
      cy += ch;
    }
  }
  if (tree.children) {
    const total = tree.children.reduce((s, c) => s + c.value, 0) || 1;
    let y = 4;
    for (const c of tree.children) {
      const h = (512 * c.value) / total;
      paint(c, 0, y, h);
      y += h;
    }
  }
  wrap.appendChild(svg);
  el.appendChild(wrap);
}

function frameToGraph(frame: EvoFrame | null) {
  const mods = (frame?.modules || []).slice(0, 24);
  const nodes = mods.map((m) => ({
    id: m.id,
    label: m.id.split("/").slice(-2).join("/"),
    path: m.id,
    degree: Math.max(1, Math.round((m.delta || 0) / 5) + 1),
    weight: m.weight,
    color: color(m.id),
  }));
  const edges: Array<{ source: string; target: string; weight: number }> = [];
  for (let i = 0; i < mods.length; i++) {
    for (let j = i + 1; j < mods.length; j++) {
      const a = mods[i];
      const b = mods[j];
      const w = Math.min(a.delta || 0, b.delta || 0);
      if (w > 0 || a.id.split("/")[0] === b.id.split("/")[0]) {
        edges.push({ source: a.id, target: b.id, weight: w || 0.5 });
      }
    }
  }
  return { nodes, edges };
}

function renderForce(
  el: HTMLElement,
  frame: EvoFrame | null,
  handlers: VizHandlers
) {
  const wrap = document.createElement("div");
  wrap.className = "viz-canvas-wrap gcanvas-host";
  el.appendChild(wrap);
  const data =
    handlers.globalCochange && handlers.globalCochange.nodes.length
      ? {
          nodes: handlers.globalCochange.nodes.map((n) => ({
            id: n.id,
            label: n.label || n.id.split("/").slice(-2).join("/"),
            path: n.path || n.id,
            degree: n.degree,
            color: n.color || color(n.id),
            layer: n.layer,
          })),
          edges: handlers.globalCochange.edges,
        }
      : frameToGraph(frame);
  if (!data.nodes.length) {
    wrap.innerHTML = `<div class="viz-empty">暂无共变节点（可播放到有变更的帧，或等待全局图加载）</div>`;
    return;
  }
  mountGraphCanvas(
    wrap,
    data,
    {
      onSelect: (path) => {
        if (path) handlers.onSelectPath?.(path);
      },
    },
    { selectedId: handlers.selectedPath || null, focusMode: true }
  );
}

function renderHeatmap(
  el: HTMLElement,
  frames: EvoFrame[],
  handlers: VizHandlers
) {
  const step = Math.max(1, Math.floor(frames.length / 40));
  const sampleIdx: number[] = [];
  for (let i = 0; i < frames.length; i += step) sampleIdx.push(i);
  const sample = sampleIdx.map((i) => ({ i, fr: frames[i] })).slice(0, 40);

  const modSet = new Map<string, number>();
  for (const { fr } of sample) {
    for (const m of fr.modules || []) {
      modSet.set(m.id, (modSet.get(m.id) || 0) + (m.delta || 0));
    }
  }
  const mods = [...modSet.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 16)
    .map(([id]) => id);

  const table = document.createElement("div");
  table.className = "heatmap";
  const head = document.createElement("div");
  head.className = "heatmap-row head";
  head.innerHTML =
    `<div class="hm-label">模块 \\ 时间</div>` +
    sample
      .map(
        ({ fr, i }, col) =>
          `<div class="hm-cell head" title="${fr.sha.slice(0, 8)} · ${fr.summary || ""}" data-fi="${i}">${col}</div>`
      )
      .join("");
  table.appendChild(head);

  const sel = handlers.selectedPath || "";

  for (const mod of mods) {
    const row = document.createElement("div");
    row.className = "heatmap-row" + (mod === sel ? " selected-row" : "");
    const lab = document.createElement("button");
    lab.className = "hm-label";
    lab.type = "button";
    lab.textContent = mod;
    lab.title = mod;
    lab.addEventListener("click", () => handlers.onSelectPath?.(mod));
    row.appendChild(lab);
    for (const { fr, i } of sample) {
      const m = (fr.modules || []).find((x) => x.id === mod);
      const d = m?.delta || 0;
      const cell = document.createElement("div");
      cell.className = "hm-cell";
      if (mod === sel) cell.classList.add("hl-row");
      const intensity = Math.min(1, d / 80);
      cell.style.background = `rgba(61, 214, 140, ${0.08 + intensity * 0.85})`;
      cell.title = `${mod}\n${fr.summary || fr.sha}\nchurn=${d}\n点击定位帧`;
      cell.addEventListener("click", () => {
        handlers.onSeekFrame?.(i);
        handlers.onSelectPath?.(mod);
      });
      row.appendChild(cell);
    }
    table.appendChild(row);
  }
  el.appendChild(table);
}
