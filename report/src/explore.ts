/**
 * Event/decision explore UI: changed files, co-change graph, unified diffs.
 */

import { mountGraphCanvas } from "./graph_canvas";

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
  impact?: {
    matched?: string | null;
    blast_radius?: number;
    nodes?: Array<{ id: string; path?: string; hop?: number; impact_score?: number }>;
  };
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
    const blast = data.impact?.blast_radius;
    host.innerHTML = `
      <div class="explore">
        <div class="explore-cols">
          <div class="explore-files">
            <div class="lbl">变更文件 <span class="muted">(${files.length})</span>
              ${blast != null ? `<span class="badge type">影响半径 ${blast}</span>` : ""}
            </div>
            <div class="file-list" id="ex-files">
              ${
                files.length
                  ? files
                      .map((f) => {
                        const active = f.path === selectedPath ? " active" : "";
                        return `<button type="button" class="file-row${active}" data-path="${esc(f.path)}">
                          <span class="ct ct-${esc(f.change_type)}">${esc(TYPE_LABEL[f.change_type] || f.change_type)}</span>
                          <span class="fp" title="${esc(f.path)}">${esc(f.path)}</span>
                          <span class="ch"><span class="add">+${f.additions}</span> <span class="del">−${f.deletions}</span></span>
                        </button>`;
                      })
                      .join("")
                  : `<div class="muted small">未解析到文件变更（可能无 git 索引或 commit 不可用）</div>`
              }
            </div>
          </div>
          <div class="explore-graph">
            <div class="lbl">文件共变 · 邻域聚焦 <span class="muted">滚轮缩放 · 拖拽平移</span></div>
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
                : `<div class="muted small">点击文件或图节点查看 unified diff；共变图支持聚焦邻域。</div>`
            }
          </div>
          <div class="diff-actions" id="ex-diff-actions"></div>
        </div>
      </div>
    `;

    const gHost = host.querySelector("#ex-cochange") as HTMLElement | null;
    if (gHost && data.cochange?.nodes?.length) {
      mountGraphCanvas(
        gHost,
        {
          nodes: data.cochange.nodes.map((n) => ({
            id: n.id,
            label: n.label,
            path: n.path || n.id,
            degree: n.degree,
          })),
          edges: data.cochange.edges,
        },
        {
          onSelect: (path) => {
            if (path) void selectFile(path);
          },
        },
        {
          selectedId: selectedPath,
          focusMode: true,
          height: 280,
          width: 640,
        }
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
