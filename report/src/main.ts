import "./styles.css";
import { renderMarkdown } from "./markdown";
import { createEvolution, type EvoFrame, type EvoManifest } from "./evolution";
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
  // VS Code / Cursor deep link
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
        "我可以结合 **本地 Git 编年**、**模块演进图**、以及同步到的 **PR/Issue** 回答问题。试试问模块热点或某次重构的原因。",
    },
  ];
  let asking = false;
  let selected:
    | { kind: "event" | "decision" | "pr" | "issue" | "module"; id: string; extra?: string }
    | null = null;
  let showRaw = false;
  let evo: ReturnType<typeof createEvolution> | null = null;
  let evoReady = false;
  let liveFrame: EvoFrame | null = null;

  function eventSummary(ev: Bundle["facts"]["events"][0]): string {
    const narr = narrativeFor(bundle!, "event_story", ev.id);
    if (narr) return oneLine(narr.replace(/^#+\s*.+\n*/, ""), 150);
    const n = (ev.linked_pr_ids || []).length;
    return n ? `关联 ${n} 个 PR · ${(ev.paths || []).length} 路径` : `${ev.event_type}`;
  }

  function openItem(
    kind: "event" | "decision" | "pr" | "issue" | "module",
    id: string,
    extra?: string
  ) {
    selected = { kind, id, extra };
    showRaw = false;
    paintModal();
  }

  function closeModal() {
    selected = null;
    document.getElementById("backdrop")?.classList.remove("open");
    document.getElementById("modal")?.classList.remove("open");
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

    if (selected.kind === "module") {
      const mod = selected.id;
      const fr = liveFrame;
      const m = fr?.modules?.find((x) => x.id === mod);
      const samplePaths = (fr ? [] : []) as string[];
      // gather paths under module from a few top events
      const related = allEvents
        .filter((e) => (e.paths || []).some((p) => p === mod || p.startsWith(mod + "/")))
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
          evo?.seekEvent(id);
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
      const issue = (bundle!.facts.issues || []).find((i) => i.id === selected!.id);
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
            <button type="button" class="details-toggle" id="toggle-raw">${showRaw ? "隐藏路径" : "查看涉及路径"}</button>
            <div class="details-panel" id="raw" style="display:${showRaw ? "block" : "none"}">${esc((ev.paths || []).slice(0, 50).join("\n"))}</div>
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
        </div>`;
      document.getElementById("modal-x")?.addEventListener("click", closeModal);
      document.getElementById("toggle-raw")?.addEventListener("click", () => {
        showRaw = !showRaw;
        paintModal();
      });
      document.getElementById("seek-evo")?.addEventListener("click", () => {
        document.getElementById("evo-section")?.scrollIntoView({ behavior: "smooth" });
        evo?.seekEvent(ev.id);
        closeModal();
      });
      modal.querySelectorAll("[data-open-pr]").forEach((b) => {
        b.addEventListener("click", () =>
          openItem("pr", (b as HTMLElement).dataset.openPr!)
        );
      });
      return;
    }

    const d = bundle!.facts.decisions.find((x) => x.id === selected!.id)!;
    const narr = narrativeFor(bundle!, "decision_rationale", d.id);
    const paths = d.paths || [];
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
        ${
          paths.length && repoPath
            ? `<div class="block"><div class="lbl">本地文件</div><ul class="ev-list">${paths
                .slice(0, 12)
                .map(
                  (p) =>
                    `<li><a href="${esc(localFileUrl(repoPath, p))}">${esc(p)}</a></li>`
                )
                .join("")}</ul></div>`
            : ""
        }
      </div>`;
    document.getElementById("modal-x")?.addEventListener("click", closeModal);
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
            (e: { id: string; title: string }) => ({ id: e.id, title: e.title })
          ),
          decisions: (data.sources?.decisions || []).map(
            (d: { id: string; title: string }) => ({ id: d.id, title: d.title })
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

  function ensureEvo() {
    if (evoReady || !manifest || !frames.length) return;
    const svg = document.getElementById("evo-svg") as SVGSVGElement | null;
    if (!svg) return;
    // only use module treemap frames
    const modFrames = frames.filter((f) => f.modules && f.modules.length) as EvoFrame[];
    if (!modFrames.length) {
      svg.innerHTML =
        '<text x="40" y="40" fill="#7d8da3" font-size="14">无模块演进数据（请重新 export 生成 animation v2）</text>';
      return;
    }
    evo = createEvolution(svg, manifest, modFrames, {
      onFrame: (fr) => {
        liveFrame = fr;
        const meta = document.getElementById("evo-meta");
        const scrub = document.getElementById("evo-scrub") as HTMLInputElement | null;
        if (meta && fr) {
          meta.innerHTML = `<strong>${esc(fr.sha.slice(0, 10))}</strong> · ${esc(shortDate(fr.authored_at))} · ${esc(fr.summary || "")}`;
        }
        if (scrub && fr) scrub.value = String(fr.i);
      },
      onModuleClick: (modId, fr) => {
        liveFrame = fr;
        openItem("module", modId);
      },
    });
    evoReady = true;
  }

  function render() {
    const events = allEvents.slice(0, showEventCount);
    const head = (bundle!.meta.head || "").slice(0, 8);
    const frameCount = frames.filter((f) => f.modules?.length).length;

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

      <main class="main">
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
          <h2>模块演进地图</h2>
          <span class="hint">Treemap 随时间变化 · 点击模块联动本地路径</span>
        </div>
        <section class="evo-panel">
          <div class="evo-stage">
            <svg id="evo-svg" width="100%" height="100%" preserveAspectRatio="xMidYMid meet"></svg>
            <div class="evo-float" id="evo-meta">准备就绪</div>
          </div>
          <div class="evo-controls">
            <button type="button" class="btn-send" id="evo-play" style="padding:8px 12px">▶ 播放演进</button>
            <button type="button" class="suggest" id="evo-pause">暂停</button>
            <input id="evo-scrub" type="range" min="0" max="${Math.max(frameCount - 1, 0)}" value="0" style="flex:1;accent-color:var(--green)" />
            <select id="evo-speed" class="suggest" style="border-radius:8px">
              <option value="0.5">0.5×</option>
              <option value="1" selected>1×</option>
              <option value="2">2×</option>
              <option value="4">4×</option>
            </select>
          </div>
          <div class="evo-rail" id="evo-rail" title="事件与 PR 标记"></div>
        </section>

        <div class="section-head">
          <h2>时间线 · 关键事件</h2>
          <span class="hint">精选重点，点击查看 · 可跳转演进图与 PR</span>
        </div>
        <div class="timeline">
          ${events
            .map((ev) => {
              const major = (ev.importance || 0) >= MAJOR;
              const prn = (ev.linked_pr_ids || []).length;
              return `<div class="tl-item${major ? " major" : ""}">
              <div class="tl-card" data-kind="event" data-id="${esc(ev.id)}">
                <div class="tl-meta">
                  <span class="badge date">${shortDate(ev.authored_at)}</span>
                  <span class="badge type">${esc(ev.event_type)}</span>
                  ${major ? '<span class="badge major">重点</span>' : ""}
                  ${prn ? `<span class="badge src">${prn} PR</span>` : ""}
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
          <span class="hint">含 PR 挖掘的决策（source=pr）会标出</span>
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
          if (kind === "event") evo?.seekEvent(id);
          else {
            const pr = manifest!.pull_requests?.find((p) => p.id === id);
            if (pr) evo?.seekCommitT(pr.t);
          }
          openItem(kind, id);
        });
      });
    }

    // inject evo styles once
    if (!document.getElementById("evo-css")) {
      const st = document.createElement("style");
      st.id = "evo-css";
      st.textContent = `
        .evo-panel{background:var(--surface);border:1px solid var(--line);border-radius:14px;overflow:hidden;margin-bottom:28px}
        .evo-stage{position:relative;height:min(52vh,520px);background:radial-gradient(ellipse at 50% 40%,#152033, #0a0c10 70%)}
        .evo-stage svg{width:100%;height:100%;display:block}
        .evo-float{position:absolute;left:12px;top:12px;right:12px;font-size:12px;color:var(--secondary);
          background:rgba(10,12,16,.75);border:1px solid var(--line);border-radius:999px;padding:6px 12px;
          font-family:var(--mono);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
        .evo-controls{display:flex;gap:10px;align-items:center;padding:10px 12px;border-top:1px solid var(--line);background:var(--surface-2)}
        .evo-rail{position:relative;height:18px;margin:0 12px 12px;border-radius:8px;background:linear-gradient(90deg,#1a2230,#121820)}
        .evo-rail .mark{position:absolute;top:3px;width:10px;height:10px;border-radius:50%;transform:translateX(-50%);border:0;padding:0}
        .evo-rail .mark.ev{background:var(--blue);box-shadow:0 0 0 3px var(--blue-soft)}
        .evo-rail .mark.pr{background:var(--violet);box-shadow:0 0 0 3px var(--violet-soft);border-radius:2px}
        .empty-hint{color:var(--muted);font-size:13px;padding:12px;border:1px dashed var(--line);border-radius:12px}
        .badge.major{background:var(--green-soft);color:var(--green)}
      `;
      document.head.appendChild(st);
    }

    requestAnimationFrame(() => {
      evoReady = false;
      evo?.destroy();
      evo = null;
      ensureEvo();
      document.getElementById("evo-play")?.addEventListener("click", () => {
        ensureEvo();
        evo?.play();
      });
      document.getElementById("evo-pause")?.addEventListener("click", () =>
        evo?.pause()
      );
      document.getElementById("evo-speed")?.addEventListener("change", (e) => {
        evo?.setSpeed(Number((e.target as HTMLSelectElement).value));
      });
      document.getElementById("evo-scrub")?.addEventListener("input", (e) => {
        evo?.seekIndex(Number((e.target as HTMLInputElement).value));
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
