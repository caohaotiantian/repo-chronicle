/**
 * Event/decision explore UI: changed files, co-change graph, unified diffs.
 */

function esc(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export type ExploreFile = {
  path: string;
  change_type: string;
  additions: number;
  deletions: number;
  commits?: string[];
  old_path?: string | null;
};

export type CochangeGraph = {
  nodes: Array<{ id: string; label: string; path: string; degree: number }>;
  edges: Array<{ source: string; target: string; weight: number }>;
};

export type ExplorePayload = {
  ok?: boolean;
  files?: ExploreFile[];
  cochange?: CochangeGraph;
  hierarchy?: unknown;
  event?: { primary_sha?: string; shas?: string[] };
  decision?: { created_at_commit?: string | null };
  shas?: string[];
  error?: string;
};

export type DiffPayload = {
  ok?: boolean;
  path: string;
  sha: string;
  diff: string;
  additions: number;
  deletions: number;
  error?: string;
};

const TYPE_LABEL: Record<string, string> = {
  A: "新增",
  M: "修改",
  D: "删除",
  R: "重命名",
  C: "复制",
};

export async function fetchEventExplore(eventId: string): Promise<ExplorePayload> {
  const res = await fetch(`/api/event/${encodeURIComponent(eventId)}/explore`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { error?: string }).error || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function fetchDecisionExplore(
  decisionId: string
): Promise<ExplorePayload> {
  const res = await fetch(
    `/api/decision/${encodeURIComponent(decisionId)}/explore`
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { error?: string }).error || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function fetchFileDiff(sha: string, path: string): Promise<DiffPayload> {
  const q = new URLSearchParams({ sha, path });
  const res = await fetch(`/api/diff?${q}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { error?: string }).error || `HTTP ${res.status}`);
  }
  return res.json();
}

function defaultSha(data: ExplorePayload): string {
  return (
    data.event?.primary_sha ||
    data.event?.shas?.[0] ||
    data.decision?.created_at_commit ||
    data.shas?.[0] ||
    ""
  );
}

function shaForFile(f: ExploreFile, data: ExplorePayload): string {
  return f.commits?.[0] || defaultSha(data);
}

/** Color-code unified diff lines for display. */
export function formatDiffHtml(diff: string): string {
  return diff
    .split("\n")
    .map((line) => {
      let cls = "diff-ctx";
      if (line.startsWith("+++") || line.startsWith("---")) cls = "diff-meta";
      else if (line.startsWith("@@")) cls = "diff-hunk";
      else if (line.startsWith("+")) cls = "diff-add";
      else if (line.startsWith("-")) cls = "diff-del";
      else if (line.startsWith("diff ") || line.startsWith("index "))
        cls = "diff-meta";
      return `<div class="${cls}">${esc(line) || " "}</div>`;
    })
    .join("");
}

/** Simple SVG force layout for co-change graph. */
export function renderCochangeSvg(
  graph: CochangeGraph,
  onSelect: (path: string) => void
): SVGSVGElement {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 640 320");
  svg.classList.add("cochange-svg");
  const nodes = (graph.nodes || []).slice(0, 28).map((n, i) => {
    const ang = (i / Math.max(graph.nodes.length, 1)) * Math.PI * 2;
    return {
      ...n,
      x: 320 + Math.cos(ang) * 110,
      y: 160 + Math.sin(ang) * 100,
      vx: 0,
      vy: 0,
    };
  });
  const idIdx = new Map(nodes.map((n, i) => [n.id, i]));
  const edges = (graph.edges || [])
    .map((e) => {
      const si = idIdx.get(e.source);
      const ti = idIdx.get(e.target);
      if (si === undefined || ti === undefined) return null;
      return { si, ti, w: e.weight };
    })
    .filter(Boolean) as Array<{ si: number; ti: number; w: number }>;

  for (let iter = 0; iter < 60; iter++) {
    for (let i = 0; i < nodes.length; i++) {
      for (let j = i + 1; j < nodes.length; j++) {
        let dx = nodes[j].x - nodes[i].x;
        let dy = nodes[j].y - nodes[i].y;
        const dist = Math.hypot(dx, dy) || 0.01;
        const rep = 4000 / (dist * dist);
        dx /= dist;
        dy /= dist;
        nodes[i].vx -= dx * rep;
        nodes[i].vy -= dy * rep;
        nodes[j].vx += dx * rep;
        nodes[j].vy += dy * rep;
      }
    }
    for (const e of edges) {
      let dx = nodes[e.ti].x - nodes[e.si].x;
      let dy = nodes[e.ti].y - nodes[e.si].y;
      const dist = Math.hypot(dx, dy) || 0.01;
      const force = (dist - 90) * 0.012 * Math.min(e.w, 6);
      dx /= dist;
      dy /= dist;
      nodes[e.si].vx += dx * force;
      nodes[e.si].vy += dy * force;
      nodes[e.ti].vx -= dx * force;
      nodes[e.ti].vy -= dy * force;
    }
    for (const n of nodes) {
      n.vx += (320 - n.x) * 0.008;
      n.vy += (160 - n.y) * 0.008;
      n.x += n.vx * 0.55;
      n.y += n.vy * 0.55;
      n.vx *= 0.55;
      n.vy *= 0.55;
      n.x = Math.max(28, Math.min(612, n.x));
      n.y = Math.max(24, Math.min(296, n.y));
    }
  }

  for (const e of edges.slice(0, 80)) {
    const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
    line.setAttribute("x1", String(nodes[e.si].x));
    line.setAttribute("y1", String(nodes[e.si].y));
    line.setAttribute("x2", String(nodes[e.ti].x));
    line.setAttribute("y2", String(nodes[e.ti].y));
    line.setAttribute("stroke", "rgba(201,166,255,0.35)");
    line.setAttribute("stroke-width", String(Math.min(1 + e.w * 0.4, 5)));
    svg.appendChild(line);
  }
  for (const n of nodes) {
    const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
    g.style.cursor = "pointer";
    g.addEventListener("click", () => onSelect(n.path || n.id));
    const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    c.setAttribute("cx", String(n.x));
    c.setAttribute("cy", String(n.y));
    c.setAttribute("r", String(7 + Math.min(n.degree, 8)));
    c.setAttribute("fill", "#5c7cfa");
    c.setAttribute("stroke", "#eef2f7");
    c.setAttribute("stroke-width", "1");
    const title = document.createElementNS("http://www.w3.org/2000/svg", "title");
    title.textContent = `${n.path} (共现 ${n.degree})`;
    c.appendChild(title);
    const t = document.createElementNS("http://www.w3.org/2000/svg", "text");
    t.setAttribute("x", String(n.x));
    t.setAttribute("y", String(n.y + 18));
    t.setAttribute("text-anchor", "middle");
    t.setAttribute("fill", "#a8b3c4");
    t.setAttribute("font-size", "9");
    t.textContent = n.label.length > 16 ? n.label.slice(0, 14) + "…" : n.label;
    g.appendChild(c);
    g.appendChild(t);
    svg.appendChild(g);
  }
  return svg;
}

export type ExploreMountOpts = {
  data: ExplorePayload;
  repoPath?: string;
  localFileUrl?: (repo: string, rel: string) => string;
  onError?: (msg: string) => void;
};

/**
 * Mount explore UI (files + cochange + diff) into a host element.
 * Returns teardown.
 */
export function mountExplorePanel(
  host: HTMLElement,
  opts: ExploreMountOpts
): () => void {
  const { data, repoPath, localFileUrl } = opts;
  const files = data.files || [];
  let selectedPath: string | null = null;
  let loadingDiff = false;

  function paint() {
    host.innerHTML = `
      <div class="explore">
        <div class="explore-cols">
          <div class="explore-files">
            <div class="lbl">变更文件 <span class="muted">(${files.length})</span></div>
            <div class="file-list" id="ex-files">
              ${
                files.length
                  ? files
                      .map((f) => {
                        const churn = f.additions + f.deletions;
                        const active = f.path === selectedPath ? " active" : "";
                        return `<button type="button" class="file-row${active}" data-path="${esc(f.path)}">
                          <span class="ct ct-${esc(f.change_type)}">${esc(TYPE_LABEL[f.change_type] || f.change_type)}</span>
                          <span class="fp" title="${esc(f.path)}">${esc(f.path)}</span>
                          <span class="ch"><span class="add">+${f.additions}</span> <span class="del">−${f.deletions}</span>${churn ? "" : ""}</span>
                        </button>`;
                      })
                      .join("")
                  : `<div class="muted small">未解析到文件变更（可能无 git 索引或 commit 不可用）</div>`
              }
            </div>
          </div>
          <div class="explore-graph">
            <div class="lbl">文件共变关系 <span class="muted">同 commit 共同修改</span></div>
            <div class="cochange-host" id="ex-cochange"></div>
          </div>
        </div>
        <div class="explore-diff" id="ex-diff">
          <div class="lbl">修改对比 ${selectedPath ? `· <code>${esc(selectedPath)}</code>` : ""}</div>
          <div class="diff-body" id="ex-diff-body">
            ${
              selectedPath
                ? loadingDiff
                  ? `<div class="muted">加载 diff…</div>`
                  : ""
                : `<div class="muted small">点击左侧文件查看 unified diff；也可从共变图节点进入。</div>`
            }
          </div>
          <div class="diff-actions" id="ex-diff-actions"></div>
        </div>
      </div>
    `;

    const gHost = host.querySelector("#ex-cochange") as HTMLElement | null;
    if (gHost && data.cochange?.nodes?.length) {
      gHost.appendChild(
        renderCochangeSvg(data.cochange, (path) => {
          void selectFile(path);
        })
      );
    } else if (gHost) {
      gHost.innerHTML = `<div class="muted small">无共变边（单文件提交或数据不足）</div>`;
    }

    host.querySelectorAll(".file-row").forEach((btn) => {
      btn.addEventListener("click", () => {
        const path = (btn as HTMLElement).dataset.path!;
        void selectFile(path);
      });
    });

    if (selectedPath && !loadingDiff) {
      // re-render preserves selected — diff filled after async
    }
  }

  async function selectFile(path: string) {
    selectedPath = path;
    loadingDiff = true;
    paint();
    const file = files.find((f) => f.path === path);
    const sha = file ? shaForFile(file, data) : defaultSha(data);
    const body = host.querySelector("#ex-diff-body") as HTMLElement | null;
    const actions = host.querySelector("#ex-diff-actions") as HTMLElement | null;
    if (!sha) {
      loadingDiff = false;
      if (body)
        body.innerHTML = `<div class="muted">无可用 commit SHA，无法生成 diff。</div>`;
      paint();
      return;
    }
    try {
      const diff = await fetchFileDiff(sha, path);
      loadingDiff = false;
      // re-paint list active state then inject diff
      paint();
      const b = host.querySelector("#ex-diff-body") as HTMLElement | null;
      const a = host.querySelector("#ex-diff-actions") as HTMLElement | null;
      if (b) {
        if (diff.error && !diff.diff) {
          b.innerHTML = `<div class="muted">${esc(diff.error)}</div>`;
        } else {
          b.innerHTML = `<div class="diff-stats"><span class="add">+${diff.additions}</span> <span class="del">−${diff.deletions}</span> · <code>${esc(sha.slice(0, 12))}</code></div>
            <pre class="diff-pre">${formatDiffHtml(diff.diff || "(empty)")}</pre>`;
        }
      }
      if (a) {
        const links: string[] = [];
        if (repoPath && localFileUrl) {
          links.push(
            `<a href="${esc(localFileUrl(repoPath, path))}">在编辑器打开</a>`
          );
        }
        a.innerHTML = links.join(" · ");
      }
    } catch (e) {
      loadingDiff = false;
      paint();
      const b = host.querySelector("#ex-diff-body") as HTMLElement | null;
      if (b)
        b.innerHTML = `<div class="muted">加载失败：${esc(String(e).slice(0, 160))}<br/>请确认使用 <code>repo-chronicle serve --path &lt;本地仓库&gt;</code> 启动。</div>`;
    }
  }

  paint();
  return () => {
    host.innerHTML = "";
  };
}
