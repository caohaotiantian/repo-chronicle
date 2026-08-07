import "./styles.css";
import { renderMarkdown } from "./markdown";
import type { EvoFrame, EvoManifest } from "./evolution";
import {
  fetchDecisionExplore,
  fetchEventExplore,
  mountExplorePanel,
  type ExplorePayload,
} from "./explore";
import {
  VIZ_CATALOG,
  VIZ_PRIMARY,
  renderVizMode,
  type VizModeId,
} from "./viz_modes";
import type { AnimFrame, Bundle } from "./types";

type TourStep = {
  order: number;
  kind: string;
  title: string;
  description: string;
  event_ids?: string[];
  path_hints?: string[];
  modules?: Array<{ module: string; layer_name?: string }>;
  commit_count?: number;
  cta?: string;
  event_type?: string;
  authored_at?: string;
};

type CochangePayload = {
  nodes: Array<{
    id: string;
    label?: string;
    path?: string;
    degree?: number;
    color?: string;
    layer?: string;
  }>;
  edges: Array<{ source: string; target: string; weight?: number }>;
  communities?: Array<{ id: string; label: string; size: number; members: string[] }>;
  layers?: Array<{ id: string; name: string; color: string }>;
};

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

function esc(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function md(text: string): string {
  return text ? renderMarkdown(text) : "";
}

function shortDate(iso?: string): string {
  return iso ? iso.slice(0, 10) : "—";
}

function oneLine(text: string, n = 140): string {
  const t = text.replace(/\s+/g, " ").trim();
  return t.length > n ? t.slice(0, n - 1) + "…" : t;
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

function localFileUrl(repoPath: string | undefined, rel: string): string {
  if (!repoPath) return "";
  const abs = `${repoPath.replace(/\/$/, "")}/${rel}`.replace(/\\/g, "/");
  return `vscode://file${abs.startsWith("/") ? abs : `/${abs}`}`;
}

type ChatMsg = {
  role: "user" | "assistant";
  content: string;
  sources?: {
    events: Array<{ id: string; title: string }>;
    decisions: Array<{ id: string; title: string }>;
  };
};

const SUGGESTIONS = [
  "这个项目整体经历了哪些阶段？",
  "哪些模块变更最剧烈？",
  "有哪些和 PR 相关的决策？",
  "最近有哪些重要变更？",
];

async function main() {
  const app = document.getElementById("app")!;
  app.innerHTML = `<div class="boot"><div class="spinner"></div><p>加载编年史…</p></div>`;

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
    app.innerHTML = `<div class="boot"><h1>repo-chronicle</h1>
      <p>未找到数据。请：</p>
      <pre>repo-chronicle serve --path &lt;repo&gt; --port 8787 --open</pre></div>`;
    return;
  }

  let manifest: EvoManifest | null = null;
  let frames: AnimFrame[] = [];
  try {
    manifest = await loadJSON<EvoManifest>(base + bundle.animation.manifest);
    frames = await loadFrames(base + bundle.animation.frames);
  } catch {
    manifest = null;
  }

  const modFrames = frames.filter(
    (f) => f.modules && f.modules.length
  ) as EvoFrame[];

  const repoPath = bundle.meta.repo_path || manifest?.repo_path || "";
  const metrics = bundle.facts.metrics;
  const dateRange = (metrics.date_range as string[] | undefined) || [];
  const abstract = narrativeFor(bundle, "repo_abstract", null);
  const prs = bundle.facts.pull_requests || [];
  const issues = bundle.facts.issues || [];

  const MAJOR = 0.35;
  // Chronological evolution (oldest first); importance only for badges
  const allEvents = [...bundle.facts.events].sort((a, b) => {
    const ta = a.authored_at || "";
    const tb = b.authored_at || "";
    if (ta !== tb) return ta < tb ? -1 : 1;
    return (b.importance || 0) - (a.importance || 0);
  });
  // show more high-signal events first window: all major + fill
  const majorIds = new Set(
    allEvents.filter((e) => (e.importance || 0) >= MAJOR).map((e) => e.id)
  );
  let showEventCount = Math.min(
    Math.max(12, majorIds.size + 4),
    allEvents.length
  );
  const topDecisions = [...bundle.facts.decisions]
    .sort((a, b) => (b.confidence || 0) - (a.confidence || 0))
    .slice(0, 8);

  const prById = new Map(prs.map((p) => [p.id, p]));
  const chat: ChatMsg[] = [
    {
      role: "assistant",
      content:
        "我可以结合 **本地 Git 编年**、**模块演进图**、以及同步到的 **PR/Issue** 回答问题。打开关键事件可看变更文件、共变关系与 diff。",
    },
  ];
  let asking = false;
  const prefersLight =
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-color-scheme: light)").matches;
  let theme: "dark" | "light" = (() => {
    try {
      const t = localStorage.getItem("rc-theme");
      if (t === "light" || t === "dark") return t;
    } catch {
      /* ignore */
    }
    return prefersLight ? "light" : "dark";
  })();
  let chatOpen = (() => {
    try {
      const v = localStorage.getItem("rc-chat-open");
      if (v === "0") return false;
      if (v === "1") return true;
    } catch {
      /* ignore */
    }
    return typeof window !== "undefined" ? window.innerWidth >= 960 : true;
  })();
  let selected:
    | {
        kind: "event" | "decision" | "pr" | "issue" | "module";
        id: string;
        extra?: string;
      }
    | null = null;
  let exploreCache = new Map<string, ExplorePayload>();
  let exploreTeardown: (() => void) | null = null;
  let exploreLoading = false;
  let exploreError: string | null = null;
  let showRaw = false;

  let vizMode: VizModeId = "dual";
  let frameIndex = Math.max(0, modFrames.length - 1);
  let playing = false;
  let playTimer: number | null = null;
  let speed = 1;
  let liveFrame: EvoFrame | null = modFrames[frameIndex] || null;
  let showCatalog = true;
  let showMoreViz = false;
  let selectedPath: string | null = null;
  let pathHistory: string[] = [];
  let globalCochange: CochangePayload | null = null;
  let tour: TourStep[] = [];
  let tourStep = 0;
  let tourActive = false;
  let searchQ = "";
  let searchHits: Array<{ kind: string; id: string; title: string }> = [];
  let impactInfo: {
    path: string;
    blast: number;
    neighbors: Array<{ path: string; hop: number; score: number; layer?: string }>;
  } | null = null;

  // preload global cochange + tour
  void fetch("/api/cochange")
    .then((r) => (r.ok ? r.json() : null))
    .then((d) => {
      if (d?.ok || d?.nodes) {
        globalCochange = {
          nodes: d.nodes || [],
          edges: d.edges || [],
          communities: d.communities,
          layers: d.layers,
        };
        paintViz();
      }
    })
    .catch(() => {});
  void fetch("/api/tour")
    .then((r) => (r.ok ? r.json() : null))
    .then((d) => {
      if (d?.steps) tour = d.steps as TourStep[];
    })
    .catch(() => {});

  function eventSummary(ev: Bundle["facts"]["events"][0]): string {
    const narr = narrativeFor(bundle!, "event_story", ev.id);
    if (narr) return oneLine(narr.replace(/^#+\s*.+\n*/, ""), 160);
    if (ev.summary) return oneLine(ev.summary.replace(/\*\*/g, ""), 160);
    const n = ev.commit_count || (ev.shas || []).length || 1;
    const mods = (ev.modules || []).map((m) => m.module).slice(0, 3);
    const bits = [`${n} 次提交归纳`];
    if (mods.length) bits.push(mods.join(" · "));
    const prn = (ev.linked_pr_ids || []).length;
    if (prn) bits.push(`${prn} PR`);
    return bits.join(" · ");
  }

  const TYPE_LABEL: Record<string, string> = {
    feature: "能力",
    refactor: "重构",
    release: "发布",
    infra: "基建",
    docs: "文档",
    milestone: "里程碑",
    other: "变更",
  };

  function openItem(
    kind: "event" | "decision" | "pr" | "issue" | "module",
    id: string,
    extra?: string
  ) {
    exploreTeardown?.();
    exploreTeardown = null;
    exploreError = null;
    exploreLoading = false;
    showRaw = false;
    selected = { kind, id, extra };
    paintModal();
  }

  function closeModal() {
    exploreTeardown?.();
    exploreTeardown = null;
    selected = null;
    document.getElementById("backdrop")?.classList.remove("open");
    document.getElementById("modal")?.classList.remove("open");
  }

  async function loadExplore(kind: "event" | "decision", id: string) {
    const key = `${kind}:${id}`;
    if (exploreCache.has(key)) return exploreCache.get(key)!;
    exploreLoading = true;
    exploreError = null;
    paintModalShell();
    try {
      const data =
        kind === "event"
          ? await fetchEventExplore(id)
          : await fetchDecisionExplore(id);
      exploreCache.set(key, data);
      exploreLoading = false;
      return data;
    } catch (e) {
      exploreLoading = false;
      exploreError = String(e);
      return null;
    }
  }

  function paintModalShell() {
    // partial re-render of explore zone only if present
    const zone = document.getElementById("explore-zone");
    if (!zone) {
      paintModal();
      return;
    }
    if (exploreLoading) {
      zone.innerHTML = `<div class="muted small" style="padding:12px">解析变更文件与共变关系…</div>`;
    } else if (exploreError) {
      zone.innerHTML = `<div class="muted small" style="padding:12px">探索数据不可用：${esc(exploreError)}。请用 <code>repo-chronicle serve --path &lt;仓库&gt;</code> 启动。</div>`;
    }
  }

  function paintModal() {
    const backdrop = document.getElementById("backdrop");
    const modal = document.getElementById("modal");
    if (!backdrop || !modal || !selected) {
      closeModal();
      return;
    }
    backdrop.classList.add("open");
    modal.classList.add("open");
    modal.classList.toggle(
      "modal-wide",
      selected.kind === "event" || selected.kind === "decision"
    );

    if (selected.kind === "module") {
      const mod = selected.id;
      const fr = liveFrame;
      const m = fr?.modules?.find((x) => x.id === mod);
      const related = allEvents
        .filter((e) =>
          (e.paths || []).some((p) => p === mod || p.startsWith(mod + "/"))
        )
        .slice(0, 5);
      modal.innerHTML = `
        <div class="modal-head">
          <div style="flex:1;min-width:0">
            <span class="badge type">module</span>
            <h3>${esc(mod)}</h3>
          </div>
          <button type="button" class="modal-close" id="modal-x">✕</button>
        </div>
        <div class="modal-body">
          <div class="block">
            <div class="lbl">与本地仓库联动</div>
            <div class="md">
              ${
                repoPath
                  ? `- 仓库根：\`${esc(repoPath)}\`
- [在 VS Code / Cursor 中打开目录](${localFileUrl(repoPath, mod)})
- 当前帧 commit：\`${esc(fr?.sha || "—")}\`
- 提交说明：${esc(fr?.summary || "—")}`
                  : "_导出数据中未包含 repo_path，请用 `repo-chronicle serve --path <本地仓库>` 重新导出。_"
              }
            </div>
          </div>
          <div class="block">
            <div class="lbl">当前演进帧</div>
            <div class="md">
              - 累计权重：**${m?.weight ?? "—"}**
              - 本帧 churn：**${m?.delta ?? 0}**（+${m?.adds ?? 0} / -${m?.dels ?? 0}）
              - 本帧文件数：${m?.files ?? 0}
            </div>
          </div>
          ${
            related.length
              ? `<div class="block"><div class="lbl">相关事件</div><ul class="ev-list">${related
                  .map(
                    (e) =>
                      `<li><button type="button" data-jump-event="${esc(e.id)}" style="color:var(--blue);text-align:left">${esc(e.title)}</button></li>`
                  )
                  .join("")}</ul></div>`
              : ""
          }
        </div>`;
      document.getElementById("modal-x")?.addEventListener("click", closeModal);
      modal.querySelectorAll("[data-jump-event]").forEach((b) => {
        b.addEventListener("click", () => {
          const id = (b as HTMLElement).dataset.jumpEvent!;
          openItem("event", id);
          seekEvent(id);
        });
      });
      return;
    }

    if (selected.kind === "pr") {
      const pr = prById.get(selected.id);
      if (!pr) return;
      modal.innerHTML = `
        <div class="modal-head">
          <div style="flex:1;min-width:0">
            <span class="badge type">PR #${pr.number}</span>
            <span class="badge src">${esc(pr.state)}</span>
            <h3>${esc(pr.title)}</h3>
          </div>
          <button type="button" class="modal-close" id="modal-x">✕</button>
        </div>
        <div class="modal-body">
          <div class="block">
            <div class="lbl">平台联动</div>
            <div class="md">
              - 作者：${esc(pr.author || "—")}
              - 平台：${esc(pr.platform)}
              ${pr.url ? `- [在浏览器打开 PR](${esc(pr.url)})` : ""}
              - 关联 commits：${(pr.linked_commit_shas || []).length}
            </div>
          </div>
          <div class="block">
            <div class="lbl">描述</div>
            <div class="md">${md(pr.body || "_无描述_").slice(0, 4000)}</div>
          </div>
        </div>`;
      document.getElementById("modal-x")?.addEventListener("click", closeModal);
      return;
    }

    if (selected.kind === "issue") {
      const issue = (bundle!.facts.issues || []).find(
        (i) => i.id === selected!.id
      );
      if (!issue) return;
      modal.innerHTML = `
        <div class="modal-head">
          <div style="flex:1;min-width:0">
            <span class="badge type">Issue #${issue.number}</span>
            <span class="badge src">${esc(issue.state)}</span>
            <h3>${esc(issue.title)}</h3>
          </div>
          <button type="button" class="modal-close" id="modal-x">✕</button>
        </div>
        <div class="modal-body">
          <div class="block md">
            ${issue.url ? `[打开 Issue](${esc(issue.url)}) · ` : ""}标签：${esc((issue.labels || []).join(", ") || "—")}
          </div>
          <div class="block"><div class="lbl">正文</div><div class="md">${md(issue.body || "_无_").slice(0, 4000)}</div></div>
        </div>`;
      document.getElementById("modal-x")?.addEventListener("click", closeModal);
      return;
    }

    if (selected.kind === "event") {
      const ev = bundle!.facts.events.find((e) => e.id === selected!.id)!;
      const narr = narrativeFor(bundle!, "event_story", ev.id);
      const linked = (ev.linked_pr_ids || [])
        .map((id) => prById.get(id))
        .filter(Boolean);
      const cacheKey = `event:${ev.id}`;
      const cached = exploreCache.get(cacheKey);
      const nCommits = ev.commit_count || (ev.shas || []).length || 1;
      const commits = ev.commits || [];
      const mods = (ev.modules || [])
        .map((m) => m.module)
        .slice(0, 6);
      const story = narr || ev.summary || "_暂无提炼说明_";

      modal.innerHTML = `
        <div class="modal-head">
          <div style="flex:1;min-width:0">
            <span class="badge type">${esc(TYPE_LABEL[ev.event_type] || ev.event_type)}</span>
            ${(ev.importance || 0) >= MAJOR ? '<span class="badge major">重点</span>' : ""}
            <span class="badge src">${nCommits} 次提交归纳</span>
            <h3>${esc(ev.title)}</h3>
          </div>
          <button type="button" class="modal-close" id="modal-x">✕</button>
        </div>
        <div class="modal-body">
          <div class="block">
            <div class="lbl">提炼说明</div>
            <div class="md">${md(story)}</div>
          </div>
          <div class="block">
            <div class="lbl">要点</div>
            <div class="md">
- **时间**：${esc((ev.date_range && ev.date_range[0] !== ev.date_range[1]) ? `${ev.date_range[0]} → ${ev.date_range[1]}` : shortDate(ev.authored_at))}
- **重要度**：${(ev.importance ?? 0).toFixed(2)}
- **聚合提交**：${nCommits} 次（一对多）
${mods.length ? `- **主题模块**：${mods.map((m) => `\`${m}\``).join(" · ")}` : ""}
${linked.length ? `- **关联 PR**：${linked.map((p) => `#${p!.number}`).join(", ")}` : ""}
            </div>
            <button type="button" class="details-toggle" id="seek-evo">在演进图中定位</button>
          </div>
          <div class="block">
            <div class="lbl">关联提交 <span class="muted">（支撑证据，点击展开）</span></div>
            <button type="button" class="show-more" id="toggle-commits" style="margin:0">${showRaw ? "收起提交列表" : `显示 ${nCommits} 条关联提交`}</button>
            <div id="commits-panel" style="display:${showRaw ? "block" : "none"};margin-top:8px">
              <ul class="commit-evidence">${
                commits.length
                  ? commits
                      .map(
                        (c) =>
                          `<li><code>${esc(c.sha.slice(0, 10))}</code>
                          <span class="muted">${esc(shortDate(c.authored_at))}</span>
                          <div class="q">${esc(c.summary)}</div></li>`
                      )
                      .join("")
                  : `<li class="muted small">导出包中无提交明细；服务端 explore 会补全文件变更。</li>`
              }</ul>
            </div>
          </div>
          ${
            linked.length
              ? `<div class="block"><div class="lbl">Pull Requests</div><ul class="ev-list">${linked
                  .map(
                    (p) =>
                      `<li><button type="button" data-open-pr="${esc(p!.id)}" style="color:var(--blue);text-align:left">#${p!.number} ${esc(p!.title)}</button>
                      ${p!.url ? ` · <a href="${esc(p!.url)}" target="_blank" rel="noreferrer">打开</a>` : ""}</li>`
                  )
                  .join("")}</ul></div>`
              : ""
          }
          <div class="block">
            <div class="lbl">变更探索</div>
            <div id="explore-zone">${
              exploreLoading
                ? `<div class="muted small">解析变更文件与共变关系…</div>`
                : exploreError
                  ? `<div class="muted small">探索数据不可用：${esc(exploreError)}</div>`
                  : cached
                    ? ""
                    : `<div class="muted small">加载中…</div>`
            }</div>
          </div>
        </div>`;
      document.getElementById("modal-x")?.addEventListener("click", closeModal);
      document.getElementById("toggle-commits")?.addEventListener("click", () => {
        showRaw = !showRaw;
        paintModal();
      });
      document.getElementById("seek-evo")?.addEventListener("click", () => {
        document
          .getElementById("evo-section")
          ?.scrollIntoView({ behavior: "smooth" });
        seekEvent(ev.id);
        closeModal();
      });
      modal.querySelectorAll("[data-open-pr]").forEach((b) => {
        b.addEventListener("click", () =>
          openItem("pr", (b as HTMLElement).dataset.openPr!)
        );
      });

      const zone = document.getElementById("explore-zone");
      if (cached && zone) {
        exploreTeardown?.();
        exploreTeardown = mountExplorePanel(zone, {
          data: cached,
          repoPath,
          localFileUrl,
        });
      } else if (!exploreLoading) {
        void loadExplore("event", ev.id).then((data) => {
          if (!selected || selected.kind !== "event" || selected.id !== ev.id)
            return;
          paintModal();
          if (data) {
            const z = document.getElementById("explore-zone");
            if (z) {
              exploreTeardown?.();
              exploreTeardown = mountExplorePanel(z, {
                data,
                repoPath,
                localFileUrl,
              });
            }
          }
        });
      }
      return;
    }

    // decision — lead with refined decision text; evidence is drill-down
    const d = bundle!.facts.decisions.find((x) => x.id === selected!.id)!;
    const narr = narrativeFor(bundle!, "decision_rationale", d.id);
    const cacheKey = `decision:${d.id}`;
    const cached = exploreCache.get(cacheKey);
    const body = narr || d.decision || d.context || "_无提炼说明_";

    modal.innerHTML = `
      <div class="modal-head">
        <div style="flex:1;min-width:0">
          <span class="badge ${esc(d.status)}">${esc(d.status)}</span>
          <span class="badge src">${esc(d.source_type)}</span>
          <h3>${esc(d.title)}</h3>
        </div>
        <button type="button" class="modal-close" id="modal-x">✕</button>
      </div>
      <div class="modal-body">
        <div class="block"><div class="lbl">决策说明（提炼）</div><div class="md">${md(body)}</div></div>
        ${
          d.context && d.context !== d.decision
            ? `<div class="block"><div class="lbl">背景</div><div class="md">${md(d.context)}</div></div>`
            : ""
        }
        <div class="block">
          <div class="lbl">支撑证据 <span class="muted">（来源引用，非原始流水账）</span></div>
          <ul class="ev-list">${(d.evidence || [])
            .slice(0, 8)
            .map(
              (e) =>
                `<li><div class="k">${esc(e.kind)} · <code>${esc(e.ref.slice(0, 14))}</code></div><div class="q">${esc(e.quote || "")}</div></li>`
            )
            .join("") || "<li class=\"muted small\">无证据</li>"}</ul>
        </div>
        <div class="block">
          <div class="lbl">相关文件变更</div>
          <div id="explore-zone">${
            exploreLoading
              ? `<div class="muted small">解析变更文件与共变关系…</div>`
              : exploreError
                ? `<div class="muted small">探索数据不可用：${esc(exploreError)}</div>`
                : cached
                  ? ""
                  : `<div class="muted small">加载中…</div>`
          }</div>
        </div>
      </div>`;
    document.getElementById("modal-x")?.addEventListener("click", closeModal);

    const zone = document.getElementById("explore-zone");
    if (cached && zone) {
      exploreTeardown?.();
      exploreTeardown = mountExplorePanel(zone, {
        data: cached,
        repoPath,
        localFileUrl,
      });
    } else if (!exploreLoading) {
      void loadExplore("decision", d.id).then((data) => {
        if (
          !selected ||
          selected.kind !== "decision" ||
          selected.id !== d.id
        )
          return;
        paintModal();
        if (data) {
          const z = document.getElementById("explore-zone");
          if (z) {
            exploreTeardown?.();
            exploreTeardown = mountExplorePanel(z, {
              data,
              repoPath,
              localFileUrl,
            });
          }
        }
      });
    }
  }

  async function ask(question: string) {
    if (!question.trim() || asking) return;
    chat.push({ role: "user", content: question.trim() });
    asking = true;
    render();
    try {
      const res = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: question.trim() }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      if (!data.ok) throw new Error(data.error || "ask failed");
      chat.push({
        role: "assistant",
        content: data.answer || "（无回答）",
        sources: {
          events: (data.sources?.events || []).map(
            (e: { id: string; title: string }) => ({
              id: e.id,
              title: e.title,
            })
          ),
          decisions: (data.sources?.decisions || []).map(
            (d: { id: string; title: string }) => ({
              id: d.id,
              title: d.title,
            })
          ),
        },
      });
    } catch (e) {
      chat.push({
        role: "assistant",
        content: `问答服务暂不可用（${String(e).slice(0, 100)}）。请使用 \`repo-chronicle serve\` 启动以启用 AI。`,
      });
    } finally {
      asking = false;
      render();
      const box = document.getElementById("chat-msgs");
      if (box) box.scrollTop = box.scrollHeight;
    }
  }

  function stopPlay() {
    playing = false;
    if (playTimer != null) {
      window.clearInterval(playTimer);
      playTimer = null;
    }
    const btn = document.getElementById("evo-play");
    if (btn) btn.textContent = "▶ 播放演进";
  }

  function startPlay() {
    if (!modFrames.length) return;
    playing = true;
    const btn = document.getElementById("evo-play");
    if (btn) btn.textContent = "⏸ 播放中";
    if (playTimer != null) window.clearInterval(playTimer);
    playTimer = window.setInterval(() => {
      frameIndex = (frameIndex + 1) % modFrames.length;
      paintViz();
    }, Math.max(80, 420 / speed));
  }

  function seekEvent(eventId: string) {
    if (!manifest) return;
    const ev = manifest.events.find((e) => e.id === eventId);
    if (!ev) return;
    // find nearest frame by t
    let best = 0;
    let bestD = Infinity;
    for (let i = 0; i < modFrames.length; i++) {
      const d = Math.abs(modFrames[i].t - ev.t);
      if (d < bestD) {
        bestD = d;
        best = i;
      }
    }
    frameIndex = best;
    paintViz();
  }

  function seekCommitT(t: number) {
    let best = 0;
    let bestD = Infinity;
    for (let i = 0; i < modFrames.length; i++) {
      const d = Math.abs(modFrames[i].t - t);
      if (d < bestD) {
        bestD = d;
        best = i;
      }
    }
    frameIndex = best;
    paintViz();
  }

  function pushPath(path: string) {
    selectedPath = path;
    if (pathHistory[pathHistory.length - 1] !== path) {
      pathHistory = [...pathHistory.slice(-19), path];
    }
  }

  async function loadImpact(path: string) {
    impactInfo = { path, blast: 0, neighbors: [] };
    paintInspector();
    try {
      const res = await fetch(
        `/api/impact?path=${encodeURIComponent(path)}&depth=2`
      );
      if (!res.ok) return;
      const d = await res.json();
      if (selectedPath !== path) return; // stale
      impactInfo = {
        path: d.matched || path,
        blast: d.blast_radius ?? 0,
        neighbors: (d.nodes || [])
          .filter((n: { hop?: number }) => (n.hop ?? 0) > 0)
          .slice(0, 12)
          .map(
            (n: {
              path?: string;
              id: string;
              hop?: number;
              impact_score?: number;
              layer?: string;
            }) => ({
              path: n.path || n.id,
              hop: n.hop ?? 0,
              score: n.impact_score ?? 0,
              layer: n.layer,
            })
          ),
      };
      paintInspector();
    } catch {
      /* offline */
    }
  }

  function paintInspector() {
    const el = document.getElementById("inspector-body");
    if (!el) return;
    if (!selectedPath) {
      el.innerHTML = `<div class="muted small">在共变图 / 热力图中选择模块，查看层级、影响半径与相关事件。</div>`;
      return;
    }
    const related = allEvents
      .filter((e) =>
        (e.paths || []).some(
          (p) =>
            p === selectedPath ||
            p.startsWith((selectedPath || "") + "/") ||
            (selectedPath || "").startsWith(p + "/")
        )
      )
      .slice(0, 5);
    el.innerHTML = `
      <div class="insp-path"><code>${esc(selectedPath)}</code></div>
      ${
        repoPath
          ? `<a class="insp-link" href="${esc(localFileUrl(repoPath, selectedPath))}">在编辑器打开</a>`
          : ""
      }
      <div class="lbl" style="margin-top:10px">影响半径 (共变 BFS)</div>
      <div class="md small">${
        impactInfo && impactInfo.path
          ? `匹配 <code>${esc(impactInfo.path)}</code> · blast <strong>${impactInfo.blast}</strong>`
          : "加载中…"
      }</div>
      <ul class="insp-list">
        ${(impactInfo?.neighbors || [])
          .map(
            (n) =>
              `<li><button type="button" data-insp-path="${esc(n.path)}">h${n.hop} · ${esc(n.path)}</button>
              <span class="muted">${n.layer || ""} · ${n.score.toFixed(2)}</span></li>`
          )
          .join("")}
      </ul>
      ${
        related.length
          ? `<div class="lbl">相关事件</div><ul class="insp-list">${related
              .map(
                (e) =>
                  `<li><button type="button" data-insp-event="${esc(e.id)}">${esc(e.title)}</button></li>`
              )
              .join("")}</ul>`
          : ""
      }
      ${
        pathHistory.length > 1
          ? `<button type="button" class="suggest" id="insp-back">← 返回上一路径</button>`
          : ""
      }
    `;
    el.querySelectorAll("[data-insp-path]").forEach((b) => {
      b.addEventListener("click", () => {
        const p = (b as HTMLElement).dataset.inspPath!;
        pushPath(p);
        void loadImpact(p);
        paintViz();
        paintInspector();
      });
    });
    el.querySelectorAll("[data-insp-event]").forEach((b) => {
      b.addEventListener("click", () =>
        openItem("event", (b as HTMLElement).dataset.inspEvent!)
      );
    });
    document.getElementById("insp-back")?.addEventListener("click", () => {
      pathHistory.pop();
      const prev = pathHistory[pathHistory.length - 1] || null;
      selectedPath = prev;
      if (prev) void loadImpact(prev);
      paintViz();
      paintInspector();
    });
  }

  function paintViz() {
    const host = document.getElementById("viz-host");
    const meta = document.getElementById("evo-meta");
    const scrub = document.getElementById(
      "evo-scrub"
    ) as HTMLInputElement | null;
    const fr = modFrames[frameIndex] || null;
    liveFrame = fr;
    if (scrub) scrub.value = String(frameIndex);
    if (meta && fr) {
      meta.innerHTML = `<strong>${esc(fr.sha.slice(0, 10))}</strong> · ${esc(shortDate(fr.authored_at))} · ${esc(fr.summary || "")}${selectedPath ? ` · <span class="sel">${esc(selectedPath)}</span>` : ""}`;
    } else if (meta && !fr) {
      meta.textContent = "无模块帧数据";
    }
    if (!host) return;
    renderVizMode(host, vizMode, fr, modFrames, manifest, {
      selectedPath,
      globalCochange,
      onSelectPath: (path) => {
        pushPath(path);
        void loadImpact(path);
        paintInspector();
        paintViz();
      },
      onSeekFrame: (i) => {
        stopPlay();
        frameIndex = Math.max(0, Math.min(modFrames.length - 1, i));
        paintViz();
      },
    });
    paintInspector();
  }

  function paintTourChrome() {
    const box = document.getElementById("tour-body");
    if (!box) return;
    if (!tourActive || !tour.length) {
      box.classList.remove("open");
      box.innerHTML = "";
      return;
    }
    const step = tour[tourStep];
    if (!step) return;
    box.classList.add("open");
    const dots = tour
      .map(
        (_, i) =>
          `<button type="button" class="tour-dot${i === tourStep ? " on" : ""}" data-tour-i="${i}" aria-label="步骤 ${i + 1}"></button>`
      )
      .join("");
    const mods = (step.modules || step.path_hints || [])
      .slice(0, 4)
      .map((m) => {
        const label = typeof m === "string" ? m : m.module;
        return `<button type="button" class="chip" data-tour-mod="${esc(label)}">${esc(label)}</button>`;
      })
      .join("");
    box.innerHTML = `
      <div class="tour-player">
        <div class="tour-progress">${dots}</div>
        <div class="tour-step-head">
          <span class="badge type">${step.order} / ${tour.length}</span>
          ${step.event_type ? `<span class="badge type">${esc(TYPE_LABEL[step.event_type] || step.event_type)}</span>` : ""}
          ${step.commit_count && step.commit_count > 1 ? `<span class="badge src">${step.commit_count} 提交</span>` : ""}
          ${step.authored_at ? `<span class="badge date">${esc(shortDate(step.authored_at))}</span>` : ""}
        </div>
        <h3 class="tour-title">${esc(step.title)}</h3>
        <div class="tour-desc md">${md(step.description)}</div>
        ${mods ? `<div class="tour-mods">${mods}</div>` : ""}
        <div class="tour-actions">
          <button type="button" class="suggest" id="tour-prev2" ${tourStep <= 0 ? "disabled" : ""}>← 上一步</button>
          <button type="button" class="btn-send" id="tour-next2" style="padding:8px 14px">
            ${tourStep >= tour.length - 1 ? "完成" : "下一步 →"}
          </button>
          ${
            step.event_ids?.[0]
              ? `<button type="button" class="suggest" id="tour-open-ev">打开此事件</button>`
              : ""
          }
          <button type="button" class="details-toggle" id="tour-close">退出导览</button>
        </div>
        ${step.cta ? `<p class="tour-cta muted small">${esc(step.cta)}</p>` : ""}
      </div>`;
    box.querySelectorAll("[data-tour-i]").forEach((b) => {
      b.addEventListener("click", () => {
        tourStep = Number((b as HTMLElement).dataset.tourI);
        applyTourStep();
      });
    });
    box.querySelectorAll("[data-tour-mod]").forEach((b) => {
      b.addEventListener("click", () => {
        const p = (b as HTMLElement).dataset.tourMod!;
        pushPath(p);
        void loadImpact(p);
        paintViz();
      });
    });
    document.getElementById("tour-prev2")?.addEventListener("click", () => {
      tourStep = Math.max(0, tourStep - 1);
      applyTourStep();
    });
    document.getElementById("tour-next2")?.addEventListener("click", () => {
      if (tourStep >= tour.length - 1) {
        tourActive = false;
        paintTourChrome();
        return;
      }
      tourStep += 1;
      applyTourStep();
    });
    document.getElementById("tour-open-ev")?.addEventListener("click", () => {
      if (step.event_ids?.[0]) openItem("event", step.event_ids[0]);
    });
    document.getElementById("tour-close")?.addEventListener("click", () => {
      tourActive = false;
      paintTourChrome();
    });
  }

  function applyTourStep() {
    const step = tour[tourStep];
    if (!step) return;
    tourActive = true;
    if (step.path_hints?.[0]) {
      pushPath(step.path_hints[0]);
      void loadImpact(step.path_hints[0]);
    }
    if (step.event_ids?.[0]) {
      seekEvent(step.event_ids[0]);
      // flash timeline card
      document.querySelectorAll(".tl-card").forEach((el) => {
        el.classList.toggle(
          "active",
          (el as HTMLElement).dataset.id === step.event_ids![0]
        );
      });
    }
    paintViz();
    paintTourChrome();
    document.getElementById("tour-body")?.scrollIntoView({
      behavior: "smooth",
      block: "nearest",
    });
  }

  function catalogHtml(): string {
    const primary = VIZ_CATALOG.filter((c) => VIZ_PRIMARY.includes(c.id));
    const more = VIZ_CATALOG.filter((c) => !VIZ_PRIMARY.includes(c.id));
    return `<div class="viz-catalog ${showCatalog ? "open" : ""}" id="viz-catalog">
      <div class="viz-catalog-head">
        <strong>探索视图（共变 · 热力 · 双栏）</strong>
        <button type="button" class="details-toggle" id="toggle-catalog">${showCatalog ? "收起" : "说明"}</button>
      </div>
      ${
        showCatalog
          ? `<div class="viz-cards">${primary
              .map(
                (c) => `<button type="button" class="viz-card${c.id === vizMode ? " active" : ""}" data-viz="${c.id}">
                <div class="viz-card-title">${esc(c.title)}</div>
                <div class="viz-card-blurb">${esc(c.blurb)}</div>
                <div class="viz-card-pros">${esc(c.pros)}</div>
              </button>`
              )
              .join("")}</div>`
          : ""
      }
      <div class="viz-tabs">
        ${primary
          .map(
            (c) =>
              `<button type="button" class="viz-tab${c.id === vizMode ? " active" : ""}" data-viz="${c.id}">${esc(c.title)}</button>`
          )
          .join("")}
        <button type="button" class="viz-tab" id="more-viz">${showMoreViz ? "收起更多" : "更多视图"}</button>
      </div>
      ${
        showMoreViz
          ? `<div class="viz-tabs" style="margin-top:6px">${more
              .map(
                (c) =>
                  `<button type="button" class="viz-tab${c.id === vizMode ? " active" : ""}" data-viz="${c.id}">${esc(c.title)}</button>`
              )
              .join("")}</div>`
          : ""
      }
    </div>`;
  }

  function applyTheme() {
    document.documentElement.setAttribute("data-theme", theme);
    try {
      localStorage.setItem("rc-theme", theme);
    } catch {
      /* ignore */
    }
  }

  function applyChatOpen() {
    app.classList.toggle("chat-open", chatOpen);
    try {
      localStorage.setItem("rc-chat-open", chatOpen ? "1" : "0");
    } catch {
      /* ignore */
    }
  }

  function wireReveal() {
    const nodes = app.querySelectorAll(".reveal");
    if (!("IntersectionObserver" in window)) {
      nodes.forEach((n) => n.classList.add("in"));
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (e.isIntersecting) {
            e.target.classList.add("in");
            io.unobserve(e.target);
          }
        }
      },
      { rootMargin: "0px 0px -8% 0px", threshold: 0.08 }
    );
    nodes.forEach((n) => io.observe(n));
  }

  function wireNavActive() {
    const links = [...app.querySelectorAll(".nav-link")] as HTMLElement[];
    const sections = links
      .map((l) => document.getElementById(l.dataset.nav || ""))
      .filter(Boolean) as HTMLElement[];
    if (!sections.length || !("IntersectionObserver" in window)) return;
    const io = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((e) => e.isIntersecting)
          .sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
        if (!visible?.target?.id) return;
        links.forEach((l) =>
          l.classList.toggle("active", l.dataset.nav === visible.target.id)
        );
      },
      { rootMargin: "-20% 0px -55% 0px", threshold: [0.1, 0.25, 0.5] }
    );
    sections.forEach((s) => io.observe(s));
  }

  const NAV = [
    { id: "sec-overview", label: "概览" },
    { id: "evo-section", label: "探索" },
    { id: "sec-timeline", label: "时间线" },
    { id: "sec-pr", label: "PR" },
    { id: "sec-decisions", label: "决策" },
  ];

  function render() {
    const events = allEvents.slice(0, showEventCount);
    const head = (bundle!.meta.head || "").slice(0, 8);
    const frameCount = modFrames.length;
    const modeInfo = VIZ_CATALOG.find((c) => c.id === vizMode);
    applyTheme();

    app.className = chatOpen ? "chat-open" : "";
    app.innerHTML = `
      <header class="topbar">
        <div class="brand">
          <div class="logo">RC</div>
          <div>
            <h1>项目演进编年史</h1>
            <p>${esc(bundle!.meta.repo_name || "")} · ${shortDate(dateRange[0])} → ${shortDate(dateRange[1])} · ${head}
            ${repoPath ? ` · <span title="${esc(repoPath)}">本地仓库已关联</span>` : ""}</p>
          </div>
        </div>
        <nav class="nav" aria-label="主导航">
          ${NAV.map(
            (n) =>
              `<a class="nav-link" href="#${n.id}" data-nav="${n.id}">${n.label}</a>`
          ).join("")}
        </nav>
        <div class="top-actions">
          <button type="button" class="icon-btn" id="theme-toggle" title="切换明暗主题" aria-label="切换主题">
            ${theme === "dark" ? "☀" : "☾"}
          </button>
          <button type="button" class="icon-btn${chatOpen ? " active" : ""}" id="chat-toggle" title="折叠/展开 AI 问答" aria-label="AI 问答">
            ✦
          </button>
        </div>
      </header>
      <nav class="nav-mobile" aria-label="移动导航">
        ${NAV.map(
          (n) =>
            `<a class="nav-link" href="#${n.id}" data-nav="${n.id}">${n.label}</a>`
        ).join("")}
      </nav>

      <main class="main main-wide">
        <section class="section-block reveal" id="sec-overview">
          <div class="kpis reveal-stagger">
            <div class="kpi"><span>提交</span><strong>${metrics.total_commits ?? "—"}</strong></div>
            <div class="kpi"><span>作者</span><strong>${metrics.total_authors ?? "—"}</strong></div>
            <div class="kpi"><span>PR</span><strong>${prs.length || metrics.pull_requests || 0}</strong></div>
            <div class="kpi"><span>Issue</span><strong>${issues.length || metrics.issues || 0}</strong></div>
          </div>
          ${
            abstract
              ? `<section class="story" style="margin-top:16px"><div class="label">总览叙事</div><div class="md">${md(abstract)}</div></section>`
              : ""
          }
        </section>

        <section class="section-block reveal" id="evo-section">
          <div class="section-head">
            <h2>结构探索 · 共变 / 热力</h2>
            <span class="hint">${esc(modeInfo?.pros || "")} · 邻域聚焦 · 影响半径</span>
          </div>
          <div class="workspace-tools">
            <div class="search-bar">
              <input id="ws-search" type="search" placeholder="搜索提炼后的事件 / 决策 / 模块…" value="${esc(searchQ)}" />
              <button type="button" class="suggest" id="ws-search-btn">搜索</button>
            </div>
            <div class="tour-bar">
              <button type="button" class="btn-send" id="tour-start" style="padding:6px 12px">🧭 开始演进导览</button>
            </div>
          </div>
          <div id="tour-body" class="tour-body ${tourActive ? "open" : ""}"></div>
          <div id="search-hits" class="search-hits"></div>
          <div class="evo-panel workspace">
            ${catalogHtml()}
            <div class="workspace-grid">
              <div class="evo-stage-wrap">
                <div class="evo-stage" id="viz-host"></div>
                <div class="evo-float" id="evo-meta">准备就绪</div>
              </div>
              <aside class="inspector">
                <div class="lbl">检视器 · 影响 / 路径</div>
                <div id="inspector-body" class="inspector-body"></div>
                ${
                  globalCochange?.communities?.length
                    ? `<div class="lbl" style="margin-top:12px">共变社区</div>
                  <ul class="insp-list">${globalCochange.communities
                    .slice(0, 6)
                    .map(
                      (c) =>
                        `<li><button type="button" data-comm="${esc(c.members[0] || "")}">${esc(c.label)}</button>
                        <span class="muted">${c.size}</span></li>`
                    )
                    .join("")}</ul>`
                    : ""
                }
                ${
                  globalCochange?.layers
                    ? `<div class="layer-legend">${globalCochange.layers
                        .map(
                          (l) =>
                            `<span class="layer-chip" style="--lc:${esc(l.color)}">${esc(l.name)}</span>`
                        )
                        .join("")}</div>`
                    : ""
                }
              </aside>
            </div>
            <div class="evo-controls">
              <button type="button" class="btn-send" id="evo-play" style="padding:8px 12px">${playing ? "⏸ 播放中" : "▶ 播放演进"}</button>
              <button type="button" class="suggest" id="evo-pause">暂停</button>
              <input id="evo-scrub" type="range" min="0" max="${Math.max(frameCount - 1, 0)}" value="${frameIndex}" style="flex:1;accent-color:var(--green)" />
              <select id="evo-speed" class="suggest" style="border-radius:8px">
                <option value="0.5" ${speed === 0.5 ? "selected" : ""}>0.5×</option>
                <option value="1" ${speed === 1 ? "selected" : ""}>1×</option>
                <option value="2" ${speed === 2 ? "selected" : ""}>2×</option>
                <option value="4" ${speed === 4 ? "selected" : ""}>4×</option>
              </select>
            </div>
            <div class="evo-rail" id="evo-rail" title="事件与 PR 标记"></div>
          </div>
        </section>

        <section class="section-block reveal" id="sec-timeline">
          <div class="section-head">
            <h2>时间线 · 关键演进事件</h2>
            <span class="hint">已聚类提炼 · 非原始提交列表 · 点开看说明与关联 commit</span>
          </div>
          <div class="timeline reveal-stagger">
            ${events
              .map((ev) => {
                const major = (ev.importance || 0) >= MAJOR;
                const prn = (ev.linked_pr_ids || []).length;
                const nC = ev.commit_count || (ev.shas || []).length || 1;
                const mods = (ev.modules || []).slice(0, 3);
                return `<div class="tl-item${major ? " major" : ""}">
                <div class="tl-card" data-kind="event" data-id="${esc(ev.id)}">
                  <div class="tl-meta">
                    <span class="badge date">${shortDate(ev.authored_at)}</span>
                    <span class="badge type">${esc(TYPE_LABEL[ev.event_type] || ev.event_type)}</span>
                    ${major ? '<span class="badge major">重点</span>' : ""}
                    <span class="badge src">${nC} 提交</span>
                    ${prn ? `<span class="badge src">${prn} PR</span>` : ""}
                  </div>
                  <div class="tl-title">${esc(ev.title)}</div>
                  <div class="tl-summary">${esc(eventSummary(ev))}</div>
                  ${
                    mods.length
                      ? `<div class="tl-mods">${mods
                          .map((m) => `<span class="chip">${esc(m.module)}</span>`)
                          .join("")}</div>`
                      : ""
                  }
                </div>
              </div>`;
              })
              .join("")}
          </div>
          ${
            showEventCount < allEvents.length
              ? `<button type="button" class="show-more" id="more-events">显示更多（${allEvents.length - showEventCount}）</button>`
              : ""
          }
        </section>

        <section class="section-block reveal" id="sec-pr">
          <div class="section-head">
            <h2>Pull Requests</h2>
            <span class="hint">${prs.length ? "来自 GitHub/GitCode 同步" : "未同步到 PR（检查 Token 或公开 API）"}</span>
          </div>
          <div class="decision-list reveal-stagger">
            ${
              prs.length
                ? prs
                    .slice(0, 10)
                    .map(
                      (p) => `<div class="dec-card" data-kind="pr" data-id="${esc(p.id)}">
                  <div class="title">#${p.number} ${esc(p.title)}</div>
                  <div class="right">${esc(p.state)}</div>
                  <div style="display:flex;gap:6px;flex-wrap:wrap">
                    <span class="badge src">${esc(p.platform)}</span>
                    <span class="badge type">${esc(p.author || "unknown")}</span>
                    ${p.url ? `<a class="badge type" href="${esc(p.url)}" target="_blank" rel="noreferrer" onclick="event.stopPropagation()">打开 ↗</a>` : ""}
                  </div>
                  <div class="one-liner">${esc(oneLine(p.body || "", 120))}</div>
                </div>`
                    )
                    .join("")
                : `<div class="empty-hint">暂无 PR 数据。公开 GitHub 仓库 init 时会尝试同步；私有仓需 GITHUB_TOKEN / GITCODE_TOKEN。</div>`
            }
          </div>

          ${
            issues.length
              ? `<div class="section-head" style="margin-top:20px"><h2>Issues</h2><span class="hint">平台同步</span></div>
          <div class="decision-list">${issues
            .slice(0, 8)
            .map(
              (i) => `<div class="dec-card" data-kind="issue" data-id="${esc(i.id)}">
              <div class="title">#${i.number} ${esc(i.title)}</div>
              <div class="right">${esc(i.state)}</div>
              <div class="one-liner">${esc(oneLine(i.body || "", 120))}</div>
            </div>`
            )
            .join("")}</div>`
              : ""
          }
        </section>

        <section class="section-block reveal" id="sec-decisions">
          <div class="section-head">
            <h2>关键决策</h2>
            <span class="hint">提炼后的决策 · 证据可下钻</span>
          </div>
          <div class="decision-list reveal-stagger">
            ${topDecisions
              .map(
                (d) => `<div class="dec-card" data-kind="decision" data-id="${esc(d.id)}">
                <div class="title">${esc(d.title)}</div>
                <div class="right">${(d.confidence ?? 0).toFixed(2)}</div>
                <div style="display:flex;gap:6px;flex-wrap:wrap">
                  <span class="badge ${esc(d.status)}">${esc(d.status)}</span>
                  <span class="badge src">${esc(d.source_type)}</span>
                </div>
                <div class="one-liner">${esc(
                  oneLine(
                    narrativeFor(bundle!, "decision_rationale", d.id) ||
                      d.decision ||
                      "",
                    140
                  )
                )}</div>
              </div>`
              )
              .join("")}
          </div>
        </section>
      </main>

      <aside class="chat" id="chat-panel" aria-label="AI 问答">
        <div class="chat-head">
          <div class="chat-titles">
            <h2>AI 问答</h2>
            <p>基于本地 Git 索引 + 同步的 PR/Issue。可随时折叠。</p>
          </div>
          <button type="button" class="icon-btn" id="chat-close" title="折叠问答">✕</button>
        </div>
        <div class="chat-msgs" id="chat-msgs">
          ${chat
            .map(
              (m) => `<div class="msg ${m.role}">
              <div class="bubble md">${md(m.content)}</div>
              ${
                m.sources &&
                (m.sources.events.length || m.sources.decisions.length)
                  ? `<div class="sources">来源
                  ${m.sources.events
                    .map(
                      (e) =>
                        `<button type="button" data-src-event="${esc(e.id)}">事件 · ${esc(e.title)}</button>`
                    )
                    .join("")}
                  ${m.sources.decisions
                    .map(
                      (d) =>
                        `<button type="button" data-src-decision="${esc(d.id)}">决策 · ${esc(d.title)}</button>`
                    )
                    .join("")}
                </div>`
                  : ""
              }
            </div>`
            )
            .join("")}
          ${asking ? `<div class="typing">检索 facts / PR 并生成回答…</div>` : ""}
        </div>
        <div class="suggests">
          ${SUGGESTIONS.map(
            (s) =>
              `<button type="button" class="suggest" data-q="${esc(s)}">${esc(s)}</button>`
          ).join("")}
        </div>
        <div class="chat-input">
          <textarea id="q" placeholder="问：为什么迁移 symphony？哪些模块最热？" ${asking ? "disabled" : ""}></textarea>
          <div class="row">
            <span class="hint">Enter 发送</span>
            <button type="button" class="btn-send" id="send" ${asking ? "disabled" : ""}>提问</button>
          </div>
        </div>
      </aside>

      <button type="button" class="chat-fab" id="chat-fab">✦ AI 问答</button>
      <div class="modal-backdrop" id="backdrop"></div>
      <div class="modal" id="modal" role="dialog"></div>
    `;
    applyChatOpen();

    // evolution rail markers
    const rail = document.getElementById("evo-rail");
    if (rail && manifest) {
      const t1 = Math.max(manifest.t1, 1);
      const marks = [
        ...manifest.events
          .filter((e) => (e.importance || 0) >= 0.25)
          .slice(0, 40)
          .map((e) => ({
            t: e.t,
            cls: "ev",
            title: e.label,
            id: e.id,
            kind: "event" as const,
          })),
        ...(manifest.pull_requests || []).slice(0, 40).map((p) => ({
          t: p.t,
          cls: "pr",
          title: `#${p.number} ${p.title}`,
          id: p.id,
          kind: "pr" as const,
        })),
      ];
      rail.innerHTML = marks
        .map((m) => {
          const left = (m.t / t1) * 100;
          return `<button type="button" class="mark ${m.cls}" style="left:${left}%" title="${esc(m.title)}" data-rail-kind="${m.kind}" data-rail-id="${esc(m.id)}"></button>`;
        })
        .join("");
      rail.querySelectorAll("[data-rail-id]").forEach((b) => {
        b.addEventListener("click", () => {
          const kind = (b as HTMLElement).dataset.railKind as "event" | "pr";
          const id = (b as HTMLElement).dataset.railId!;
          if (kind === "event") seekEvent(id);
          else {
            const pr = manifest!.pull_requests?.find((p) => p.id === id);
            if (pr) seekCommitT(pr.t);
          }
          openItem(kind, id);
        });
      });
    }

    requestAnimationFrame(() => {
      paintViz();
      document.getElementById("evo-play")?.addEventListener("click", () => {
        if (playing) stopPlay();
        else startPlay();
      });
      document.getElementById("evo-pause")?.addEventListener("click", () =>
        stopPlay()
      );
      document.getElementById("evo-speed")?.addEventListener("change", (e) => {
        speed = Number((e.target as HTMLSelectElement).value);
        if (playing) startPlay();
      });
      document.getElementById("evo-scrub")?.addEventListener("input", (e) => {
        stopPlay();
        frameIndex = Number((e.target as HTMLInputElement).value);
        paintViz();
      });
      document.getElementById("toggle-catalog")?.addEventListener("click", () => {
        showCatalog = !showCatalog;
        render();
      });
      document.getElementById("more-viz")?.addEventListener("click", () => {
        showMoreViz = !showMoreViz;
        render();
      });
      document.querySelectorAll("[data-viz]").forEach((b) => {
        b.addEventListener("click", () => {
          vizMode = (b as HTMLElement).dataset.viz as VizModeId;
          paintViz();
          document.querySelectorAll("[data-viz]").forEach((el) => {
            el.classList.toggle(
              "active",
              (el as HTMLElement).dataset.viz === vizMode
            );
          });
          const hint = document.querySelector("#evo-section .hint");
          const info = VIZ_CATALOG.find((c) => c.id === vizMode);
          if (hint && info) hint.textContent = `${info.pros} · 邻域聚焦 · 影响半径`;
        });
      });
      document.getElementById("tour-start")?.addEventListener("click", () => {
        const start = () => {
          tourStep = 0;
          applyTourStep();
        };
        if (!tour.length) {
          void fetch("/api/tour")
            .then((r) => r.json())
            .then((d) => {
              tour = (d.steps || []) as TourStep[];
              start();
            })
            .catch(() => {
              /* offline */
            });
        } else {
          start();
        }
      });
      if (tourActive) paintTourChrome();
      const runSearch = () => {
        const input = document.getElementById(
          "ws-search"
        ) as HTMLInputElement | null;
        const q = (input?.value || "").trim();
        searchQ = q;
        const hitsEl = document.getElementById("search-hits");
        if (!q) {
          searchHits = [];
          if (hitsEl) hitsEl.innerHTML = "";
          return;
        }
        const ql = q.toLowerCase();
        const hits: Array<{ kind: string; id: string; title: string }> = [];
        for (const e of allEvents) {
          if (
            e.title.toLowerCase().includes(ql) ||
            (e.paths || []).some((p) => p.toLowerCase().includes(ql))
          ) {
            hits.push({ kind: "event", id: e.id, title: e.title });
          }
          if (hits.length >= 8) break;
        }
        for (const d of topDecisions) {
          if (d.title.toLowerCase().includes(ql) || (d.decision || "").toLowerCase().includes(ql)) {
            hits.push({ kind: "decision", id: d.id, title: d.title });
          }
        }
        // module paths from frames
        const mods = new Set<string>();
        for (const fr of modFrames.slice(-30)) {
          for (const m of fr.modules || []) {
            if (m.id.toLowerCase().includes(ql)) mods.add(m.id);
          }
        }
        for (const m of [...mods].slice(0, 6)) {
          hits.push({ kind: "module", id: m, title: m });
        }
        searchHits = hits;
        if (hitsEl) {
          hitsEl.innerHTML = hits.length
            ? hits
                .map(
                  (h) =>
                    `<button type="button" class="search-hit" data-sk="${esc(h.kind)}" data-sid="${esc(h.id)}">${esc(h.kind)} · ${esc(h.title)}</button>`
                )
                .join("")
            : `<span class="muted small">无本地匹配</span>`;
          hitsEl.querySelectorAll(".search-hit").forEach((b) => {
            b.addEventListener("click", () => {
              const kind = (b as HTMLElement).dataset.sk!;
              const id = (b as HTMLElement).dataset.sid!;
              if (kind === "module") {
                pushPath(id);
                void loadImpact(id);
                paintViz();
              } else if (kind === "event") openItem("event", id);
              else openItem("decision", id);
            });
          });
        }
      };
      document.getElementById("ws-search-btn")?.addEventListener("click", runSearch);
      document.getElementById("ws-search")?.addEventListener("keydown", (e) => {
        if ((e as KeyboardEvent).key === "Enter") runSearch();
      });
      document.querySelectorAll("[data-comm]").forEach((b) => {
        b.addEventListener("click", () => {
          const p = (b as HTMLElement).dataset.comm!;
          if (!p) return;
          pushPath(p);
          void loadImpact(p);
          paintViz();
        });
      });
    });

    document.querySelectorAll("[data-kind]").forEach((el) => {
      el.addEventListener("click", () => {
        const kind = (el as HTMLElement).dataset.kind as
          | "event"
          | "decision"
          | "pr"
          | "issue";
        openItem(kind, (el as HTMLElement).dataset.id!);
      });
    });
    document.getElementById("more-events")?.addEventListener("click", () => {
      showEventCount = Math.min(allEvents.length, showEventCount + 10);
      render();
    });
    document.getElementById("backdrop")?.addEventListener("click", closeModal);
    document.querySelectorAll("[data-q]").forEach((b) => {
      b.addEventListener("click", () => ask((b as HTMLElement).dataset.q || ""));
    });
    document.querySelectorAll("[data-src-event]").forEach((b) => {
      b.addEventListener("click", () =>
        openItem("event", (b as HTMLElement).dataset.srcEvent!)
      );
    });
    document.querySelectorAll("[data-src-decision]").forEach((b) => {
      b.addEventListener("click", () =>
        openItem("decision", (b as HTMLElement).dataset.srcDecision!)
      );
    });
    const ta = document.getElementById("q") as HTMLTextAreaElement | null;
    const send = () => {
      if (!ta) return;
      const v = ta.value;
      ta.value = "";
      ask(v);
    };
    document.getElementById("send")?.addEventListener("click", send);
    ta?.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        send();
      }
    });
    document.getElementById("theme-toggle")?.addEventListener("click", () => {
      theme = theme === "dark" ? "light" : "dark";
      applyTheme();
      const btn = document.getElementById("theme-toggle");
      if (btn) btn.textContent = theme === "dark" ? "☀" : "☾";
      paintViz();
    });
    const setChat = (open: boolean) => {
      chatOpen = open;
      applyChatOpen();
      document
        .getElementById("chat-toggle")
        ?.classList.toggle("active", chatOpen);
    };
    document.getElementById("chat-toggle")?.addEventListener("click", () =>
      setChat(!chatOpen)
    );
    document.getElementById("chat-close")?.addEventListener("click", () =>
      setChat(false)
    );
    document.getElementById("chat-fab")?.addEventListener("click", () =>
      setChat(true)
    );
    app.querySelectorAll(".nav-link").forEach((a) => {
      a.addEventListener("click", (e) => {
        const id = (a as HTMLElement).dataset.nav;
        if (!id) return;
        e.preventDefault();
        document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    });

    wireReveal();
    wireNavActive();
    if (selected) paintModal();
  }

  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (selected) closeModal();
      else if (chatOpen && window.innerWidth < 960) {
        chatOpen = false;
        applyChatOpen();
      }
    }
  });

  applyTheme();
  render();
}

main().catch((err) => {
  console.error(err);
  const app = document.getElementById("app");
  if (app) {
    app.innerHTML = `<div class="boot"><h1>加载失败</h1><pre>${String(err)}</pre></div>`;
  }
});
