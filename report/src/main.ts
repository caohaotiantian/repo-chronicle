import "./styles.css";
import type { AnimFrame, AnimManifest, Bundle } from "./types";
import { createAnimation, type AnimController } from "./animation";

/* ── data loaders ───────────────────────────────────── */

async function loadJSON<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`failed to load ${url}: ${res.status}`);
  return res.json() as Promise<T>;
}

async function loadFrames(url: string): Promise<AnimFrame[]> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`failed to load ${url}`);
  const text = await res.text();
  return text
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean)
    .map((l) => JSON.parse(l) as AnimFrame);
}

function narrativeFor(
  bundle: Bundle,
  slot: string,
  refId: string | null
): string {
  const b = bundle.narrative.blocks.find(
    (x) => x.slot === slot && (x.ref_id ?? null) === refId
  );
  return b?.text || "";
}

function shortDate(iso: string | undefined): string {
  if (!iso) return "—";
  return iso.slice(0, 10);
}

function esc(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function matchQuery(q: string, ...parts: (string | null | undefined)[]): boolean {
  if (!q) return true;
  const n = q.toLowerCase();
  return parts.some((p) => (p || "").toLowerCase().includes(n));
}

/* ── graph ──────────────────────────────────────────── */

function renderGraph(
  el: HTMLElement,
  graph: Bundle["facts"]["graph"],
  highlight?: string
) {
  el.innerHTML = "";
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("width", "100%");
  svg.setAttribute("height", "100%");
  svg.setAttribute("viewBox", "0 0 400 200");

  let nodes = graph.nodes;
  if (highlight) {
    const related = new Set<string>([highlight]);
    for (const e of graph.edges) {
      if (e.source === highlight) related.add(e.target);
      if (e.target === highlight) related.add(e.source);
    }
    nodes = graph.nodes.filter((n) => related.has(n.id)).slice(0, 40);
    if (nodes.length < 2) nodes = graph.nodes.slice(0, 40);
  } else {
    nodes = graph.nodes.slice(0, 48);
  }

  const W = 400;
  const H = 200;
  const pos = new Map<string, { x: number; y: number }>();
  nodes.forEach((n, i) => {
    const ang = (i / Math.max(nodes.length, 1)) * Math.PI * 2 - Math.PI / 2;
    const r = 70 + (i % 3) * 12;
    pos.set(n.id, {
      x: W / 2 + Math.cos(ang) * r,
      y: H / 2 + Math.sin(ang) * r * 0.85,
    });
  });

  const idSet = new Set(nodes.map((n) => n.id));
  for (const e of graph.edges) {
    if (!idSet.has(e.source) || !idSet.has(e.target)) continue;
    const a = pos.get(e.source)!;
    const b = pos.get(e.target)!;
    const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
    line.setAttribute("x1", String(a.x));
    line.setAttribute("y1", String(a.y));
    line.setAttribute("x2", String(b.x));
    line.setAttribute("y2", String(b.y));
    const hi =
      highlight && (e.source === highlight || e.target === highlight);
    line.setAttribute("stroke", hi ? "#3ecf8e" : "#2a3548");
    line.setAttribute("stroke-width", hi ? "1.5" : "1");
    line.setAttribute("opacity", hi ? "0.9" : "0.5");
    svg.appendChild(line);
  }

  for (const n of nodes) {
    const p = pos.get(n.id)!;
    const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
    const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    const isHi = n.id === highlight;
    c.setAttribute("cx", String(p.x));
    c.setAttribute("cy", String(p.y));
    c.setAttribute("r", isHi ? "6" : "3.5");
    c.setAttribute(
      "fill",
      isHi
        ? "#3ecf8e"
        : n.type === "decision"
          ? "#c4a1e8"
          : n.type === "event"
            ? "#5b9fd4"
            : "#7d8da3"
    );
    g.appendChild(c);
    if (isHi || nodes.length <= 16) {
      const t = document.createElementNS("http://www.w3.org/2000/svg", "text");
      t.setAttribute("x", String(p.x));
      t.setAttribute("y", String(p.y + 14));
      t.setAttribute("text-anchor", "middle");
      t.setAttribute("fill", "#7d8da3");
      t.setAttribute("font-size", "8");
      t.setAttribute("font-family", "JetBrains Mono, monospace");
      t.textContent = (n.label || n.id).slice(0, 18);
      g.appendChild(t);
    }
    svg.appendChild(g);
  }
  el.appendChild(svg);
}

/* ── app state ──────────────────────────────────────── */

type TabId = "timeline" | "decisions" | "animation";
type SortMode = "importance" | "time" | "confidence";

type State = {
  tab: TabId;
  query: string;
  eventType: string;
  decisionStatus: string;
  sort: SortMode;
  selected:
    | { kind: "event"; id: string }
    | { kind: "decision"; id: string }
    | null;
  heroExpanded: boolean;
};

/* ── main ───────────────────────────────────────────── */

async function main() {
  const root = document.getElementById("app")!;
  root.innerHTML = `<div class="boot"><div class="spinner"></div><p>加载编年史数据…</p></div>`;

  const candidates = [
    "./chronicle.bundle.json",
    "./data/chronicle.bundle.json",
    "../chronicle.bundle.json",
  ];
  let bundle: Bundle | null = null;
  let base = "./";
  for (const c of candidates) {
    try {
      bundle = await loadJSON<Bundle>(c);
      base = c.replace(/chronicle\.bundle\.json$/, "");
      break;
    } catch {
      /* next */
    }
  }

  if (!bundle) {
    root.innerHTML = `<div class="boot">
      <h1>repo-chronicle</h1>
      <p>未找到 chronicle.bundle.json。请先导出报告数据：</p>
      <pre>repo-chronicle export --path &lt;repo&gt; --out ./report-data
# 将 bundle / animation / 构建后的 dist 一并 serve</pre>
    </div>`;
    return;
  }

  const manifest = await loadJSON<AnimManifest>(base + bundle.animation.manifest);
  const frames = await loadFrames(base + bundle.animation.frames);

  const state: State = {
    tab: "timeline",
    query: "",
    eventType: "all",
    decisionStatus: "all",
    sort: "importance",
    selected: null,
    heroExpanded: false,
  };

  let anim: AnimController | null = null;
  let animReady = false;

  const metrics = bundle.facts.metrics;
  const dateRange = (metrics.date_range as string[] | undefined) || [];
  const abstract = narrativeFor(bundle, "repo_abstract", null);
  const eventTypes = [
    "all",
    ...Array.from(new Set(bundle.facts.events.map((e) => e.event_type))).sort(),
  ];
  const statuses = [
    "all",
    ...Array.from(new Set(bundle.facts.decisions.map((d) => d.status))).sort(),
  ];

  function filteredEvents() {
    let list = [...bundle!.facts.events];
    if (state.eventType !== "all") {
      list = list.filter((e) => e.event_type === state.eventType);
    }
    if (state.query) {
      list = list.filter((e) =>
        matchQuery(state.query, e.title, e.event_type, e.primary_sha, ...(e.paths || []))
      );
    }
    if (state.sort === "importance") {
      list.sort((a, b) => (b.importance || 0) - (a.importance || 0));
    } else {
      list.sort((a, b) => (a.authored_at || "").localeCompare(b.authored_at || ""));
    }
    return list;
  }

  function filteredDecisions() {
    let list = [...bundle!.facts.decisions];
    if (state.decisionStatus !== "all") {
      list = list.filter((d) => d.status === state.decisionStatus);
    }
    if (state.query) {
      list = list.filter((d) =>
        matchQuery(
          state.query,
          d.title,
          d.decision,
          d.context,
          d.source_type,
          ...(d.paths || [])
        )
      );
    }
    if (state.sort === "confidence") {
      list.sort((a, b) => (b.confidence || 0) - (a.confidence || 0));
    } else if (state.sort === "time") {
      /* keep original-ish order by id suffix */
      list.sort((a, b) => a.id.localeCompare(b.id));
    } else {
      list.sort((a, b) => (b.confidence || 0) - (a.confidence || 0));
    }
    return list;
  }

  function openDetail(
    kind: "event" | "decision",
    id: string,
    opts?: { seek?: boolean }
  ) {
    state.selected = { kind, id };
    renderDrawer();
    if (kind === "event" && opts?.seek !== false && anim) {
      anim.seekEvent(id);
    }
    // sync list highlights
    document.querySelectorAll(".list-item").forEach((el) => {
      const e = el as HTMLElement;
      e.classList.toggle(
        "active",
        e.dataset.kind === kind && e.dataset.id === id
      );
    });
  }

  function closeDetail() {
    state.selected = null;
    document.getElementById("drawer")?.classList.remove("open");
    document.getElementById("backdrop")?.classList.remove("open");
    document.querySelectorAll(".list-item.active").forEach((el) =>
      el.classList.remove("active")
    );
  }

  function renderDrawer() {
    const drawer = document.getElementById("drawer")!;
    const backdrop = document.getElementById("backdrop")!;
    if (!state.selected) {
      drawer.classList.remove("open");
      backdrop.classList.remove("open");
      return;
    }
    drawer.classList.add("open");
    backdrop.classList.add("open");

    if (state.selected.kind === "event") {
      const ev = bundle!.facts.events.find((e) => e.id === state.selected!.id);
      if (!ev) return;
      const narr = narrativeFor(bundle!, "event_story", ev.id);
      drawer.innerHTML = `
        <div class="drawer-head">
          <div class="titles">
            <span class="badge type">${esc(ev.event_type)}</span>
            <span class="badge fact">event</span>
            <h2>${esc(ev.title)}</h2>
          </div>
          <button class="drawer-close" type="button" id="drawer-close" aria-label="关闭">✕</button>
        </div>
        <div class="drawer-body">
          <div class="section">
            <div class="section-label"><span class="badge narr">Narrative</span> 叙事解读</div>
            <div class="narr-block prose emphasis">${esc(narr || "暂无 LLM 叙事。可在 export 时启用模型，或由 Agent 基于 facts 撰写。")}</div>
          </div>
          <div class="section">
            <div class="section-label"><span class="badge fact">Facts</span> 结构化事实</div>
            <div class="fact-block">
              <dl class="kv">
                <dt>ID</dt><dd>${esc(ev.id)}</dd>
                <dt>Commit</dt><dd>${esc(ev.primary_sha)}</dd>
                <dt>时间</dt><dd>${esc(ev.authored_at)}</dd>
                <dt>重要度</dt><dd>${(ev.importance ?? 0).toFixed(2)}</dd>
                <dt>路径数</dt><dd>${ev.paths?.length ?? 0}</dd>
              </dl>
            </div>
          </div>
          <div class="section">
            <div class="section-label">影响路径</div>
            <div class="path-chips">${(ev.paths || [])
              .slice(0, 40)
              .map((p) => `<span title="${esc(p)}">${esc(p)}</span>`)
              .join("")}${(ev.paths?.length || 0) > 40 ? `<span>+${ev.paths!.length - 40}</span>` : ""}</div>
          </div>
          <div class="section">
            <div class="section-label">关联图谱</div>
            <div class="graph-box" id="drawer-graph"></div>
          </div>
          <button type="button" class="btn btn-primary" id="btn-seek-event">在动画中定位此事件</button>
        </div>`;
      renderGraph(
        drawer.querySelector("#drawer-graph") as HTMLElement,
        bundle!.facts.graph,
        ev.id
      );
      drawer.querySelector("#drawer-close")!.addEventListener("click", closeDetail);
      drawer.querySelector("#btn-seek-event")!.addEventListener("click", () => {
        state.tab = "animation";
        render();
        ensureAnim();
        anim?.seekEvent(ev.id);
      });
    } else {
      const d = bundle!.facts.decisions.find((x) => x.id === state.selected!.id);
      if (!d) return;
      const narr = narrativeFor(bundle!, "decision_rationale", d.id);
      drawer.innerHTML = `
        <div class="drawer-head">
          <div class="titles">
            <span class="badge status-${esc(d.status)}">${esc(d.status)}</span>
            <span class="badge type">${esc(d.source_type)}</span>
            <span class="badge fact">decision</span>
            <h2>${esc(d.title)}</h2>
          </div>
          <button class="drawer-close" type="button" id="drawer-close" aria-label="关闭">✕</button>
        </div>
        <div class="drawer-body">
          <div class="section">
            <div class="section-label"><span class="badge narr">Narrative</span> 叙事解读</div>
            <div class="narr-block prose emphasis">${esc(narr || "暂无叙事块。")}</div>
          </div>
          <div class="section">
            <div class="section-label"><span class="badge fact">Facts</span> 决策正文</div>
            <div class="fact-block prose">${esc(d.decision || "—")}</div>
          </div>
          ${
            d.context
              ? `<div class="section">
            <div class="section-label">上下文 Context</div>
            <div class="prose">${esc(d.context)}</div>
          </div>`
              : ""
          }
          <div class="section">
            <div class="section-label">元数据</div>
            <div class="fact-block">
              <dl class="kv">
                <dt>置信度</dt><dd>${(d.confidence ?? 0).toFixed(2)}</dd>
                <dt>来源</dt><dd>${esc(d.source_type)}</dd>
                <dt>ID</dt><dd>${esc(d.id)}</dd>
              </dl>
            </div>
          </div>
          <div class="section">
            <div class="section-label">证据 Evidence（${d.evidence?.length || 0}）</div>
            <ul class="evidence-list">
              ${(d.evidence || [])
                .map(
                  (e) => `<li>
                <div class="kind">${esc(e.kind)} · ${esc(e.ref)}</div>
                <div class="quote">${esc(e.quote || "")}</div>
              </li>`
                )
                .join("") || "<li class='quote'>无证据记录</li>"}
            </ul>
          </div>
          ${
            d.paths?.length
              ? `<div class="section">
            <div class="section-label">相关路径</div>
            <div class="path-chips">${d.paths
              .slice(0, 30)
              .map((p) => `<span title="${esc(p)}">${esc(p)}</span>`)
              .join("")}</div>
          </div>`
              : ""
          }
          <div class="section">
            <div class="section-label">关联图谱</div>
            <div class="graph-box" id="drawer-graph"></div>
          </div>
        </div>`;
      renderGraph(
        drawer.querySelector("#drawer-graph") as HTMLElement,
        bundle!.facts.graph,
        d.id
      );
      drawer.querySelector("#drawer-close")!.addEventListener("click", closeDetail);
    }
  }

  function ensureAnim() {
    if (animReady) return;
    const canvas = document.getElementById("canvas") as HTMLCanvasElement | null;
    if (!canvas) return;
    anim = createAnimation(canvas, manifest, frames, (t) => {
      const lab = document.getElementById("tick-label");
      const scrub = document.getElementById("scrub") as HTMLInputElement | null;
      if (lab) lab.textContent = `t=${t}`;
      if (scrub) scrub.value = String(t);
      const fr = frames.find((f) => f.t === t) || frames.find((f) => f.t >= t);
      const shaEl = document.getElementById("frame-sha");
      if (shaEl && fr) shaEl.textContent = fr.sha.slice(0, 10);
    });
    animReady = true;
  }

  function renderTimelineList() {
    const events = filteredEvents();
    const byEpoch = new Map<string, typeof events>();
    for (const e of events) {
      const k = e.epoch_id || "unknown";
      if (!byEpoch.has(k)) byEpoch.set(k, []);
      byEpoch.get(k)!.push(e);
    }

    const epochs = bundle!.facts.epochs;
    let html = "";
    if (!events.length) {
      html = `<div class="empty-state">没有匹配的事件。试试清空筛选或搜索词。</div>`;
    } else if (epochs.length) {
      for (const ep of epochs) {
        const list = byEpoch.get(ep.id) || [];
        if (!list.length && state.query) continue;
        html += `<div class="epoch-block">
          <div class="epoch-title">
            <div class="id">${esc(ep.id)}</div>
            <div class="range">${shortDate(ep.start)} → ${shortDate(ep.end)}</div>
            <div class="commits">${ep.commit_count} commits · ${list.length} 事件显示中</div>
          </div>`;
        list.forEach((ev, i) => {
          html += eventItem(ev, i);
        });
        html += `</div>`;
      }
      // orphan events
      const orphan = byEpoch.get("unknown") || [];
      orphan.forEach((ev, i) => {
        html += eventItem(ev, i);
      });
    } else {
      events.forEach((ev, i) => {
        html += eventItem(ev, i);
      });
    }
    return html;
  }

  function eventItem(
    ev: Bundle["facts"]["events"][0],
    i: number
  ): string {
    const active =
      state.selected?.kind === "event" && state.selected.id === ev.id
        ? " active"
        : "";
    return `<div class="list-item${active}" data-kind="event" data-id="${esc(ev.id)}" role="button" tabindex="0">
      <div class="rank">${i + 1}</div>
      <div>
        <div class="title">${esc(ev.title)}</div>
        <div class="meta-row">
          <span class="badge type">${esc(ev.event_type)}</span>
          <span class="badge fact">${(ev.paths || []).length} paths</span>
        </div>
      </div>
      <div class="side">${shortDate(ev.authored_at)}<br/>★ ${(ev.importance ?? 0).toFixed(2)}</div>
    </div>`;
  }

  function renderDecisionList() {
    const list = filteredDecisions();
    if (!list.length) {
      return `<div class="empty-state">没有匹配的决策。</div>`;
    }
    return list
      .map((d, i) => {
        const active =
          state.selected?.kind === "decision" && state.selected.id === d.id
            ? " active"
            : "";
        return `<div class="list-item${active}" data-kind="decision" data-id="${esc(d.id)}" role="button" tabindex="0">
          <div class="rank">${i + 1}</div>
          <div>
            <div class="title">${esc(d.title)}</div>
            <div class="meta-row">
              <span class="badge status-${esc(d.status)}">${esc(d.status)}</span>
              <span class="badge type">${esc(d.source_type)}</span>
              <span class="badge fact">${d.evidence?.length || 0} evidence</span>
            </div>
          </div>
          <div class="side">${(d.confidence ?? 0).toFixed(2)}</div>
        </div>`;
      })
      .join("");
  }

  function bindListClicks(container: HTMLElement) {
    container.querySelectorAll(".list-item").forEach((el) => {
      const node = el as HTMLElement;
      const activate = () => {
        const kind = node.dataset.kind as "event" | "decision";
        const id = node.dataset.id!;
        openDetail(kind, id);
      };
      node.addEventListener("click", activate);
      node.addEventListener("keydown", (e) => {
        if ((e as KeyboardEvent).key === "Enter") activate();
      });
    });
  }

  function render() {
    const headSha = (bundle!.meta.head || "").slice(0, 8);
    root.innerHTML = `
      <header class="app-header">
        <div class="brand">
          <div class="brand-mark">RC</div>
          <div>
            <h1>repo-chronicle</h1>
            <div class="sub">head ${esc(headSha)} · ${shortDate(dateRange[0])} → ${shortDate(dateRange[1])}</div>
          </div>
        </div>
        <div class="header-actions">
          <label class="search-box">
            <span aria-hidden="true">⌕</span>
            <input id="global-search" type="search" placeholder="搜索事件、决策、路径…" value="${esc(state.query)}" />
            <kbd>/</kbd>
          </label>
        </div>
      </header>

      <section class="kpi-strip">
        <div class="kpi" style="--kpi-accent:#5b9fd4">
          <div class="label">Commits</div>
          <div class="value">${metrics.total_commits ?? "—"}</div>
          <div class="hint">${metrics.total_authors ?? "—"} 位作者</div>
        </div>
        <div class="kpi" style="--kpi-accent:#3ecf8e">
          <div class="label">Files</div>
          <div class="value">${metrics.total_files_touched ?? "—"}</div>
          <div class="hint">触及路径</div>
        </div>
        <div class="kpi" style="--kpi-accent:#5b9fd4">
          <div class="label">Events</div>
          <div class="value">${bundle!.facts.events.length}</div>
          <div class="hint">${bundle!.facts.epochs.length} 个时代</div>
        </div>
        <div class="kpi" style="--kpi-accent:#c4a1e8">
          <div class="label">Decisions</div>
          <div class="value">${bundle!.facts.decisions.length}</div>
          <div class="hint">含证据锚定</div>
        </div>
      </section>

      ${
        abstract
          ? `<section class="hero">
        <div class="hero-head">
          <h2>仓库叙事 · Narrative</h2>
          <button type="button" class="btn-link" id="hero-toggle">${state.heroExpanded ? "收起" : "展开全文"}</button>
        </div>
        <div class="hero-body${state.heroExpanded ? "" : " collapsed"}" id="hero-body">${esc(abstract)}</div>
      </section>`
          : ""
      }

      <div class="workspace">
        <nav class="tabs" role="tablist">
          <button type="button" class="tab${state.tab === "timeline" ? " active" : ""}" data-tab="timeline">
            编年时间线<span class="count">${bundle!.facts.events.length}</span>
          </button>
          <button type="button" class="tab${state.tab === "decisions" ? " active" : ""}" data-tab="decisions">
            关键决策<span class="count">${bundle!.facts.decisions.length}</span>
          </button>
          <button type="button" class="tab${state.tab === "animation" ? " active" : ""}" data-tab="animation">
            演进动画
          </button>
        </nav>

        <div class="view${state.tab === "timeline" ? " active" : ""}" id="view-timeline">
          <div class="panel-toolbar">
            <div class="chip-group" id="event-type-chips">
              ${eventTypes
                .map(
                  (t) =>
                    `<button type="button" class="chip${state.eventType === t ? " active" : ""}" data-etype="${esc(t)}">${t === "all" ? "全部类型" : esc(t)}</button>`
                )
                .join("")}
            </div>
            <select class="select-sort" id="event-sort">
              <option value="importance" ${state.sort === "importance" ? "selected" : ""}>按重要度</option>
              <option value="time" ${state.sort === "time" ? "selected" : ""}>按时间</option>
            </select>
          </div>
          <div class="view-split">
            <div class="card">
              <div class="card-head"><h3>事件列表</h3><span class="badge fact">${filteredEvents().length} 项</span></div>
              <div class="card-body" id="event-list">${renderTimelineList()}</div>
            </div>
            <div class="card">
              <div class="card-head"><h3>阅读指引</h3></div>
              <div class="card-body" style="padding:16px">
                <p class="prose">点击左侧事件打开详情抽屉：右侧为 <span class="badge narr">Narrative</span> 叙事，左侧/中部为 <span class="badge fact">Facts</span> 与证据。</p>
                <p class="prose" style="margin-top:12px">高重要度事件优先展示重构、大范围变更与发布节点。可用顶部搜索过滤路径关键字。</p>
                <p class="prose" style="margin-top:12px;color:var(--muted);font-size:13px">快捷键：<kbd>/</kbd> 聚焦搜索 · <kbd>Esc</kbd> 关闭抽屉 · <kbd>1</kbd><kbd>2</kbd><kbd>3</kbd> 切换页签</p>
              </div>
            </div>
          </div>
        </div>

        <div class="view${state.tab === "decisions" ? " active" : ""}" id="view-decisions">
          <div class="panel-toolbar">
            <div class="chip-group" id="status-chips">
              ${statuses
                .map(
                  (s) =>
                    `<button type="button" class="chip${state.decisionStatus === s ? " active" : ""}" data-status="${esc(s)}">${s === "all" ? "全部状态" : esc(s)}</button>`
                )
                .join("")}
            </div>
            <select class="select-sort" id="decision-sort">
              <option value="confidence" ${state.sort === "confidence" || state.sort === "importance" ? "selected" : ""}>按置信度</option>
              <option value="time" ${state.sort === "time" ? "selected" : ""}>按 ID</option>
            </select>
          </div>
          <div class="card" style="flex:1;min-height:420px">
            <div class="card-head"><h3>决策清单</h3><span class="badge narr">${filteredDecisions().length} 项</span></div>
            <div class="card-body" id="decision-list">${renderDecisionList()}</div>
          </div>
        </div>

        <div class="view${state.tab === "animation" ? " active" : ""}" id="view-animation">
          <div class="stage-wrap">
            <div class="stage-canvas-area">
              <canvas id="canvas"></canvas>
              <div class="stage-overlay">
                <div class="pill" id="frame-sha">—</div>
                <div class="pill">${manifest.authors?.length || 0} authors · ${manifest.keyframe_count || frames.length} frames</div>
              </div>
            </div>
            <div class="controls-bar">
              <button type="button" class="btn btn-primary" id="btn-play">▶ 播放</button>
              <button type="button" class="btn" id="btn-pause">⏸ 暂停</button>
              <div class="scrub-wrap">
                <input id="scrub" type="range" min="0" max="${manifest.t1}" value="0" />
                <span class="t-label" id="tick-label">t=0</span>
              </div>
              <select class="speed-select" id="speed" title="播放速度">
                <option value="0.5">0.5×</option>
                <option value="1" selected>1×</option>
                <option value="2">2×</option>
                <option value="4">4×</option>
              </select>
            </div>
          </div>
        </div>
      </div>

      <div class="drawer-backdrop" id="backdrop"></div>
      <aside class="drawer" id="drawer" aria-hidden="true"></aside>
    `;

    // tabs
    root.querySelectorAll(".tab").forEach((t) => {
      t.addEventListener("click", () => {
        state.tab = (t as HTMLElement).dataset.tab as TabId;
        animReady = false;
        anim?.destroy();
        anim = null;
        render();
        if (state.tab === "animation") {
          requestAnimationFrame(() => ensureAnim());
        }
      });
    });

    // search
    const search = document.getElementById("global-search") as HTMLInputElement;
    search?.addEventListener("input", () => {
      state.query = search.value.trim();
      // soft re-render lists only
      const el = document.getElementById("event-list");
      const dl = document.getElementById("decision-list");
      if (el) {
        el.innerHTML = renderTimelineList();
        bindListClicks(el);
      }
      if (dl) {
        dl.innerHTML = renderDecisionList();
        bindListClicks(dl);
      }
    });

    document.getElementById("hero-toggle")?.addEventListener("click", () => {
      state.heroExpanded = !state.heroExpanded;
      const body = document.getElementById("hero-body");
      const btn = document.getElementById("hero-toggle");
      if (body) body.classList.toggle("collapsed", !state.heroExpanded);
      if (btn) btn.textContent = state.heroExpanded ? "收起" : "展开全文";
    });

    document.querySelectorAll("[data-etype]").forEach((c) => {
      c.addEventListener("click", () => {
        state.eventType = (c as HTMLElement).dataset.etype || "all";
        render();
      });
    });
    document.querySelectorAll("[data-status]").forEach((c) => {
      c.addEventListener("click", () => {
        state.decisionStatus = (c as HTMLElement).dataset.status || "all";
        render();
      });
    });

    document.getElementById("event-sort")?.addEventListener("change", (e) => {
      state.sort = (e.target as HTMLSelectElement).value as SortMode;
      render();
    });
    document.getElementById("decision-sort")?.addEventListener("change", (e) => {
      state.sort = (e.target as HTMLSelectElement).value as SortMode;
      render();
    });

    const el = document.getElementById("event-list");
    const dl = document.getElementById("decision-list");
    if (el) bindListClicks(el);
    if (dl) bindListClicks(dl);

    document.getElementById("backdrop")?.addEventListener("click", closeDetail);

    if (state.tab === "animation") {
      requestAnimationFrame(() => {
        ensureAnim();
        document.getElementById("btn-play")?.addEventListener("click", () => {
          ensureAnim();
          anim?.play();
        });
        document.getElementById("btn-pause")?.addEventListener("click", () =>
          anim?.pause()
        );
        document.getElementById("speed")?.addEventListener("change", (e) => {
          anim?.setSpeed(Number((e.target as HTMLSelectElement).value));
        });
        document.getElementById("scrub")?.addEventListener("input", (e) => {
          anim?.seek(Number((e.target as HTMLInputElement).value));
        });
      });
    }

    if (state.selected) renderDrawer();
  }

  // keyboard
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeDetail();
      return;
    }
    if (e.key === "/" && !(e.target instanceof HTMLInputElement)) {
      e.preventDefault();
      (document.getElementById("global-search") as HTMLInputElement | null)?.focus();
    }
    if (e.target instanceof HTMLInputElement) return;
    if (e.key === "1") {
      state.tab = "timeline";
      animReady = false;
      anim?.destroy();
      anim = null;
      render();
    }
    if (e.key === "2") {
      state.tab = "decisions";
      animReady = false;
      anim?.destroy();
      anim = null;
      render();
    }
    if (e.key === "3") {
      state.tab = "animation";
      animReady = false;
      anim?.destroy();
      anim = null;
      render();
      requestAnimationFrame(() => ensureAnim());
    }
  });

  render();
}

main().catch((err) => {
  console.error(err);
  const app = document.getElementById("app");
  if (app) {
    app.innerHTML = `<div class="boot"><h1>加载失败</h1><pre>${String(err)}</pre></div>`;
  }
});
