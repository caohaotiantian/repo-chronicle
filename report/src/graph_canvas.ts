/**
 * Interactive co-change / force graph canvas.
 * Patterns: pan/zoom, focus 1-hop dimming, hover label, stage deselect
 * (reimplemented; no Sigma/React Flow deps).
 */

export type GraphNode = {
  id: string;
  label?: string;
  path?: string;
  degree?: number;
  color?: string;
  layer?: string;
  weight?: number;
  hop?: number;
  is_seed?: boolean;
};

export type GraphEdge = {
  source: string;
  target: string;
  weight?: number;
};

export type GraphData = {
  nodes: GraphNode[];
  edges: GraphEdge[];
};

export type GraphCanvasHandlers = {
  onSelect?: (path: string | null, neighbors: string[]) => void;
  onHover?: (path: string | null) => void;
};

export type GraphCanvasOpts = {
  width?: number;
  height?: number;
  selectedId?: string | null;
  focusMode?: boolean;
  highlightIds?: Set<string>;
};

type SimNode = GraphNode & {
  x: number;
  y: number;
  vx: number;
  vy: number;
  r: number;
};

function defaultColor(id: string): string {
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

export function mountGraphCanvas(
  host: HTMLElement,
  data: GraphData,
  handlers: GraphCanvasHandlers = {},
  opts: GraphCanvasOpts = {}
): { setSelected: (id: string | null) => void; destroy: () => void } {
  const W = opts.width ?? 1000;
  const H = opts.height ?? 520;
  host.innerHTML = "";
  const wrap = document.createElement("div");
  wrap.className = "gcanvas-wrap";
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.classList.add("gcanvas-svg");
  const gRoot = document.createElementNS("http://www.w3.org/2000/svg", "g");
  const gEdges = document.createElementNS("http://www.w3.org/2000/svg", "g");
  const gNodes = document.createElementNS("http://www.w3.org/2000/svg", "g");
  gRoot.appendChild(gEdges);
  gRoot.appendChild(gNodes);
  svg.appendChild(gRoot);

  const tip = document.createElement("div");
  tip.className = "gcanvas-tip";
  tip.hidden = true;

  const toolbar = document.createElement("div");
  toolbar.className = "gcanvas-toolbar";
  toolbar.innerHTML = `
    <button type="button" data-act="zoom-in" title="放大">＋</button>
    <button type="button" data-act="zoom-out" title="缩小">－</button>
    <button type="button" data-act="reset" title="重置视图">⟲</button>
    <button type="button" data-act="focus" title="聚焦邻域">◎</button>
  `;

  wrap.appendChild(svg);
  wrap.appendChild(tip);
  wrap.appendChild(toolbar);
  host.appendChild(wrap);

  const rawNodes = (data.nodes || []).slice(0, 48);
  const idSet = new Set(rawNodes.map((n) => n.id));
  const edges = (data.edges || []).filter(
    (e) => idSet.has(e.source) && idSet.has(e.target)
  );

  const nodes: SimNode[] = rawNodes.map((n, i) => {
    const ang = (i / Math.max(rawNodes.length, 1)) * Math.PI * 2;
    const deg = n.degree ?? 1;
    return {
      ...n,
      x: W / 2 + Math.cos(ang) * Math.min(W, H) * 0.28,
      y: H / 2 + Math.sin(ang) * Math.min(W, H) * 0.24,
      vx: 0,
      vy: 0,
      r: 8 + Math.min(14, Math.sqrt(deg) * 1.8),
    };
  });
  const idx = new Map(nodes.map((n, i) => [n.id, i]));
  const edgeIdx = edges
    .map((e) => {
      const si = idx.get(e.source);
      const ti = idx.get(e.target);
      if (si === undefined || ti === undefined) return null;
      return { si, ti, w: e.weight || 1 };
    })
    .filter(Boolean) as Array<{ si: number; ti: number; w: number }>;

  // force layout
  for (let iter = 0; iter < 90; iter++) {
    for (let i = 0; i < nodes.length; i++) {
      for (let j = i + 1; j < nodes.length; j++) {
        let dx = nodes[j].x - nodes[i].x;
        let dy = nodes[j].y - nodes[i].y;
        const dist = Math.hypot(dx, dy) || 0.01;
        const rep = 9000 / (dist * dist);
        dx /= dist;
        dy /= dist;
        nodes[i].vx -= dx * rep;
        nodes[i].vy -= dy * rep;
        nodes[j].vx += dx * rep;
        nodes[j].vy += dy * rep;
      }
    }
    for (const e of edgeIdx) {
      let dx = nodes[e.ti].x - nodes[e.si].x;
      let dy = nodes[e.ti].y - nodes[e.si].y;
      const dist = Math.hypot(dx, dy) || 0.01;
      const force = (dist - 110) * 0.012 * Math.min(e.w, 8);
      dx /= dist;
      dy /= dist;
      nodes[e.si].vx += dx * force;
      nodes[e.si].vy += dy * force;
      nodes[e.ti].vx -= dx * force;
      nodes[e.ti].vy -= dy * force;
    }
    for (const n of nodes) {
      n.vx += (W / 2 - n.x) * 0.006;
      n.vy += (H / 2 - n.y) * 0.006;
      n.x += n.vx * 0.55;
      n.y += n.vy * 0.55;
      n.vx *= 0.55;
      n.vy *= 0.55;
      n.x = Math.max(24, Math.min(W - 24, n.x));
      n.y = Math.max(24, Math.min(H - 24, n.y));
    }
  }

  let selected: string | null = opts.selectedId ?? null;
  let focusMode = opts.focusMode ?? true;
  let scale = 1;
  let tx = 0;
  let ty = 0;
  let panning = false;
  let panX = 0;
  let panY = 0;

  function neighborsOf(id: string): string[] {
    const out: string[] = [];
    for (const e of edges) {
      if (e.source === id) out.push(e.target);
      else if (e.target === id) out.push(e.source);
    }
    return out;
  }

  function applyTransform() {
    gRoot.setAttribute("transform", `translate(${tx},${ty}) scale(${scale})`);
  }

  function isActive(id: string): boolean {
    if (opts.highlightIds?.size) {
      if (opts.highlightIds.has(id)) return true;
    }
    if (!selected || !focusMode) return true;
    if (id === selected) return true;
    return neighborsOf(selected).includes(id);
  }

  function paint() {
    gEdges.innerHTML = "";
    gNodes.innerHTML = "";
    for (const e of edgeIdx) {
      const a = nodes[e.si];
      const b = nodes[e.ti];
      const active =
        !selected ||
        !focusMode ||
        a.id === selected ||
        b.id === selected ||
        (isActive(a.id) && isActive(b.id));
      const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
      line.setAttribute("x1", String(a.x));
      line.setAttribute("y1", String(a.y));
      line.setAttribute("x2", String(b.x));
      line.setAttribute("y2", String(b.y));
      line.setAttribute(
        "stroke",
        active ? "rgba(201,166,255,0.45)" : "rgba(60,70,90,0.2)"
      );
      line.setAttribute("stroke-width", String(Math.min(1 + e.w * 0.35, 5)));
      gEdges.appendChild(line);
    }
    for (const n of nodes) {
      const active = isActive(n.id);
      const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
      g.style.cursor = "pointer";
      g.style.opacity = active ? "1" : "0.18";
      g.dataset.id = n.id;
      const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      c.setAttribute("cx", String(n.x));
      c.setAttribute("cy", String(n.y));
      c.setAttribute("r", String(n.r));
      c.setAttribute("fill", n.color || defaultColor(n.id));
      const isSel = n.id === selected;
      c.setAttribute("stroke", isSel ? "#3dd68c" : "#eef2f7");
      c.setAttribute("stroke-width", isSel ? "2.5" : "1");
      if (n.is_seed) c.setAttribute("stroke", "#e8b84a");
      const t = document.createElementNS("http://www.w3.org/2000/svg", "text");
      t.setAttribute("x", String(n.x));
      t.setAttribute("y", String(n.y + n.r + 12));
      t.setAttribute("text-anchor", "middle");
      t.setAttribute("fill", active ? "#c8d0dc" : "#4a5568");
      t.setAttribute("font-size", "10");
      const lab = n.label || n.id.split("/").slice(-2).join("/");
      t.textContent = lab.length > 18 ? lab.slice(0, 16) + "…" : lab;
      g.appendChild(c);
      g.appendChild(t);
      g.addEventListener("click", (ev) => {
        ev.stopPropagation();
        selected = n.id;
        paint();
        handlers.onSelect?.(n.path || n.id, neighborsOf(n.id));
      });
      g.addEventListener("mouseenter", () => {
        tip.hidden = false;
        tip.textContent = `${n.path || n.id}${n.layer ? ` · ${n.layer}` : ""}${
          n.degree != null ? ` · 共现 ${n.degree}` : ""
        }`;
        handlers.onHover?.(n.path || n.id);
      });
      g.addEventListener("mouseleave", () => {
        tip.hidden = true;
        handlers.onHover?.(null);
      });
      gNodes.appendChild(g);
    }
  }

  svg.addEventListener("click", () => {
    selected = null;
    paint();
    handlers.onSelect?.(null, []);
  });

  svg.addEventListener(
    "wheel",
    (e) => {
      e.preventDefault();
      const delta = e.deltaY > 0 ? 0.9 : 1.1;
      scale = Math.max(0.35, Math.min(3.5, scale * delta));
      applyTransform();
    },
    { passive: false }
  );

  svg.addEventListener("pointerdown", (e) => {
    if ((e.target as Element).closest("g[data-id]")) return;
    panning = true;
    panX = e.clientX;
    panY = e.clientY;
    svg.setPointerCapture(e.pointerId);
  });
  svg.addEventListener("pointermove", (e) => {
    if (!panning) return;
    tx += e.clientX - panX;
    ty += e.clientY - panY;
    panX = e.clientX;
    panY = e.clientY;
    applyTransform();
  });
  svg.addEventListener("pointerup", () => {
    panning = false;
  });

  toolbar.addEventListener("click", (e) => {
    const act = (e.target as HTMLElement).closest("button")?.dataset.act;
    if (act === "zoom-in") scale = Math.min(3.5, scale * 1.2);
    if (act === "zoom-out") scale = Math.max(0.35, scale / 1.2);
    if (act === "reset") {
      scale = 1;
      tx = 0;
      ty = 0;
    }
    if (act === "focus") {
      focusMode = !focusMode;
      paint();
    }
    applyTransform();
  });

  paint();
  applyTransform();

  return {
    setSelected(id: string | null) {
      selected = id;
      paint();
      if (id) handlers.onSelect?.(id, neighborsOf(id));
    },
    destroy() {
      host.innerHTML = "";
    },
  };
}
