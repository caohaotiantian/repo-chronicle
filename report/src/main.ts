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
  renderVizMode,
  type VizModeId,
} from "./viz_modes";
import type { AnimFrame, Bundle } from "./types";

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
  const allEvents = [...bundle.facts.events].sort(
    (a, b) => (b.importance || 0) - (a.importance || 0)
  );
  let showEventCount = Math.min(10, allEvents.length);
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

  let vizMode: VizModeId = "hierarchy_treemap";
  let frameIndex = Math.max(0, modFrames.length - 1);
  let playing = false;
  let playTimer: number | null = null;
  let speed = 1;
  let liveFrame: EvoFrame | null = modFrames[frameIndex] || null;
  let showCatalog = true;

  function eventSummary(ev: Bundle["facts"]["events"][0]): string {
    const narr = narrativeFor(bundle!, "event_story", ev.id);
    if (narr) return oneLine(narr.replace(/^#+\s*.+\n*/, ""), 150);
    const n = (ev.linked_pr_ids || []).length;
    return n
      ? `关联 ${n} 个 PR · ${(ev.paths || []).length} 路径`
      : `${ev.event_type}`;
  }

  function openItem(
    kind: "event" | "decision" | "pr" | "issue" | "module",
    id: string,
    extra?: string
  ) {
    exploreTeardown?.();
    exploreTeardown = null;
    exploreError = null;
    exploreLoading = false;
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

      modal.innerHTML = `
        <div class="modal-head">
          <div style="flex:1;min-width:0">
            <span class="badge type">${esc(ev.event_type)}</span>
            ${(ev.importance || 0) >= MAJOR ? '<span class="badge major">重点</span>' : ""}
            <h3>${esc(ev.title)}</h3>
          </div>
          <button type="button" class="modal-close" id="modal-x">✕</button>
        </div>
        <div class="modal-body">
          <div class="block"><div class="lbl">叙事</div><div class="md">${md(narr || "_暂无专门叙事_")}</div></div>
          <div class="block">
            <div class="lbl">要点</div>
            <div class="md">
- **时间**：${shortDate(ev.authored_at)}
- **commit**：\`${esc(ev.primary_sha.slice(0, 12))}\`
- **重要度**：${(ev.importance ?? 0).toFixed(2)}
${linked.length ? `- **关联 PR**：${linked.map((p) => `#${p!.number}`).join(", ")}` : ""}
            </div>
            <button type="button" class="details-toggle" id="seek-evo">在模块演进图中定位</button>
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

    // decision
    const d = bundle!.facts.decisions.find((x) => x.id === selected!.id)!;
    const narr = narrativeFor(bundle!, "decision_rationale", d.id);
    const cacheKey = `decision:${d.id}`;
    const cached = exploreCache.get(cacheKey);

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
        <div class="block"><div class="lbl">叙事</div><div class="md">${md(narr || d.decision || "_无_")}</div></div>
        <div class="block">
          <div class="lbl">证据</div>
          <ul class="ev-list">${(d.evidence || [])
            .slice(0, 6)
            .map(
              (e) =>
                `<li><div class="k">${esc(e.kind)} · ${esc(e.ref)}</div><div class="q">${esc(e.quote || "")}</div></li>`
            )
            .join("")}</ul>
        </div>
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

  function paintViz() {
    const host = document.getElementById("viz-host");
    const meta = document.getElementById("evo-meta");
    const scrub = document.getElementById("evo-scrub") as HTMLInputElement | null;
    const fr = modFrames[frameIndex] || null;
    liveFrame = fr;
    if (scrub) scrub.value = String(frameIndex);
    if (meta && fr) {
      meta.innerHTML = `<strong>${esc(fr.sha.slice(0, 10))}</strong> · ${esc(shortDate(fr.authored_at))} · ${esc(fr.summary || "")}`;
    } else if (meta && !fr) {
      meta.textContent = "无模块帧数据";
    }
    if (!host) return;
    renderVizMode(host, vizMode, fr, modFrames, manifest, {
      onSelectPath: (path) => openItem("module", path),
    });
  }

  function catalogHtml(): string {
    return `<div class="viz-catalog ${showCatalog ? "open" : ""}" id="viz-catalog">
      <div class="viz-catalog-head">
        <strong>可视化方案（请选择偏好）</strong>
        <button type="button" class="details-toggle" id="toggle-catalog">${showCatalog ? "收起说明" : "展开说明"}</button>
      </div>
      ${
        showCatalog
          ? `<div class="viz-cards">${VIZ_CATALOG.map(
              (c) => `<button type="button" class="viz-card${c.id === vizMode ? " active" : ""}" data-viz="${c.id}">
                <div class="viz-card-title">${esc(c.title)}</div>
                <div class="viz-card-blurb">${esc(c.blurb)}</div>
                <div class="viz-card-pros">${esc(c.pros)}</div>
              </button>`
            ).join("")}</div>`
          : ""
      }
      <div class="viz-tabs">
        ${VIZ_CATALOG.map(
          (c) =>
            `<button type="button" class="viz-tab${c.id === vizMode ? " active" : ""}" data-viz="${c.id}">${esc(c.title)}</button>`
        ).join("")}
      </div>
    </div>`;
  }

  function render() {
    const events = allEvents.slice(0, showEventCount);
    const head = (bundle!.meta.head || "").slice(0, 8);
    const frameCount = modFrames.length;
    const modeInfo = VIZ_CATALOG.find((c) => c.id === vizMode);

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
      </header>

      <main class="main main-wide">
        <section class="kpis">
          <div class="kpi"><span>提交</span><strong>${metrics.total_commits ?? "—"}</strong></div>
          <div class="kpi"><span>作者</span><strong>${metrics.total_authors ?? "—"}</strong></div>
          <div class="kpi"><span>PR</span><strong>${prs.length || metrics.pull_requests || 0}</strong></div>
          <div class="kpi"><span>Issue</span><strong>${issues.length || metrics.issues || 0}</strong></div>
        </section>

        ${
          abstract
            ? `<section class="story"><div class="label">总览叙事</div><div class="md">${md(abstract)}</div></section>`
            : ""
        }

        <div class="section-head" id="evo-section">
          <h2>模块结构 · 多视图</h2>
          <span class="hint">${esc(modeInfo?.pros || "")} · 点击模块联动本地路径</span>
        </div>
        <section class="evo-panel">
          ${catalogHtml()}
          <div class="evo-stage-wrap">
            <div class="evo-stage" id="viz-host"></div>
            <div class="evo-float" id="evo-meta">准备就绪</div>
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
        </section>

        <div class="section-head">
          <h2>时间线 · 关键事件</h2>
          <span class="hint">点击查看变更文件、共变关系与 diff</span>
        </div>
        <div class="timeline">
          ${events
            .map((ev) => {
              const major = (ev.importance || 0) >= MAJOR;
              const prn = (ev.linked_pr_ids || []).length;
              const pathN = (ev.paths || []).length;
              return `<div class="tl-item${major ? " major" : ""}">
              <div class="tl-card" data-kind="event" data-id="${esc(ev.id)}">
                <div class="tl-meta">
                  <span class="badge date">${shortDate(ev.authored_at)}</span>
                  <span class="badge type">${esc(ev.event_type)}</span>
                  ${major ? '<span class="badge major">重点</span>' : ""}
                  ${prn ? `<span class="badge src">${prn} PR</span>` : ""}
                  ${pathN ? `<span class="badge src">${pathN} 文件</span>` : ""}
                </div>
                <div class="tl-title">${esc(ev.title)}</div>
                <div class="tl-summary">${esc(eventSummary(ev))}</div>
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

        <div class="section-head">
          <h2>Pull Requests</h2>
          <span class="hint">${prs.length ? "来自 GitHub/GitCode 同步" : "未同步到 PR（检查 Token 或公开 API）"}</span>
        </div>
        <div class="decision-list">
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
            ? `<div class="section-head"><h2>Issues</h2><span class="hint">平台同步</span></div>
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

        <div class="section-head">
          <h2>关键决策</h2>
          <span class="hint">点击可查看关联文件、共变与 diff</span>
        </div>
        <div class="decision-list">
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
      </main>

      <aside class="chat">
        <div class="chat-head">
          <h2>AI 问答</h2>
          <p>基于本地 Git 索引 + 同步的 PR/Issue 证据。请用 serve 启动以启用模型。</p>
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

      <div class="modal-backdrop" id="backdrop"></div>
      <div class="modal" id="modal" role="dialog"></div>
    `;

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
      document.querySelectorAll("[data-viz]").forEach((b) => {
        b.addEventListener("click", () => {
          vizMode = (b as HTMLElement).dataset.viz as VizModeId;
          paintViz();
          // update active states without full re-render if possible
          document.querySelectorAll("[data-viz]").forEach((el) => {
            el.classList.toggle(
              "active",
              (el as HTMLElement).dataset.viz === vizMode
            );
          });
          const hint = document.querySelector("#evo-section .hint");
          const info = VIZ_CATALOG.find((c) => c.id === vizMode);
          if (hint && info) hint.textContent = `${info.pros} · 点击模块联动本地路径`;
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
    if (selected) paintModal();
  }

  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeModal();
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
