import "./styles.css";
import { renderMarkdown } from "./markdown";
import type { Bundle } from "./types";

async function loadJSON<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`failed to load ${url}: ${res.status}`);
  return res.json() as Promise<T>;
}

function esc(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function md(text: string): string {
  if (!text) return "";
  return renderMarkdown(text);
}

function shortDate(iso?: string): string {
  if (!iso) return "—";
  return iso.slice(0, 10);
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
  "最近有哪些重要变更？",
  "有哪些架构相关的决策？",
  "为什么会引入某项重构？",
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
  for (const c of candidates) {
    try {
      bundle = await loadJSON<Bundle>(c);
      break;
    } catch {
      /* next */
    }
  }
  if (!bundle) {
    app.innerHTML = `<div class="boot">
      <h1>repo-chronicle</h1>
      <p>未找到数据文件。请先：</p>
      <pre>repo-chronicle serve --path &lt;repo&gt; --port 8787</pre>
    </div>`;
    return;
  }

  const metrics = bundle.facts.metrics;
  const dateRange = (metrics.date_range as string[] | undefined) || [];
  const abstract = narrativeFor(bundle, "repo_abstract", null);

  // Focus: top events by importance, not raw dump
  const MAJOR_THRESHOLD = 0.35;
  const allEvents = [...bundle.facts.events].sort(
    (a, b) => (b.importance || 0) - (a.importance || 0)
  );
  let showEventCount = Math.min(12, allEvents.length);

  const topDecisions = [...bundle.facts.decisions]
    .sort((a, b) => (b.confidence || 0) - (a.confidence || 0))
    .slice(0, 8);

  const chat: ChatMsg[] = [
    {
      role: "assistant",
      content:
        "我可以基于本仓库的**编年事件**与**决策证据**回答问题。尽量问「为什么 / 何时 / 有哪些关键变更」。",
    },
  ];
  let asking = false;
  let selected:
    | { kind: "event"; id: string }
    | { kind: "decision"; id: string }
    | null = null;
  let showRawDetails = false;

  function eventSummary(ev: Bundle["facts"]["events"][0]): string {
    const narr = narrativeFor(bundle!, "event_story", ev.id);
    if (narr) return oneLine(narr.replace(/^#+\s*.+\n*/, ""), 160);
    return `${ev.event_type} · ${(ev.paths || []).length} 个路径`;
  }

  function decisionLine(d: Bundle["facts"]["decisions"][0]): string {
    const narr = narrativeFor(bundle!, "decision_rationale", d.id);
    if (narr) return oneLine(narr.replace(/^#+\s*.+\n*/, ""), 150);
    return oneLine(d.decision || d.context || "", 150);
  }

  function openItem(kind: "event" | "decision", id: string) {
    selected = { kind, id };
    showRawDetails = false;
    paintModal();
  }

  function closeModal() {
    selected = null;
    document.getElementById("backdrop")?.classList.remove("open");
    document.getElementById("modal")?.classList.remove("open");
  }

  function paintModal() {
    const backdrop = document.getElementById("backdrop")!;
    const modal = document.getElementById("modal")!;
    if (!selected) {
      closeModal();
      return;
    }
    backdrop.classList.add("open");
    modal.classList.add("open");

    if (selected.kind === "event") {
      const ev = bundle!.facts.events.find((e) => e.id === selected!.id)!;
      const narr = narrativeFor(bundle!, "event_story", ev.id);
      modal.innerHTML = `
        <div class="modal-head">
          <div style="flex:1;min-width:0">
            <span class="badge type">${esc(ev.event_type)}</span>
            ${(ev.importance || 0) >= MAJOR_THRESHOLD ? '<span class="badge major">重点</span>' : ""}
            <h3>${esc(ev.title)}</h3>
          </div>
          <button type="button" class="modal-close" id="modal-x">✕</button>
        </div>
        <div class="modal-body">
          <div class="block">
            <div class="lbl">叙事</div>
            <div class="md">${md(narr || "_暂无专门叙事，以下为事件摘要。_")}</div>
          </div>
          <div class="block">
            <div class="lbl">要点</div>
            <div class="md">
              - **时间**：${esc(shortDate(ev.authored_at))}
              - **类型**：${esc(ev.event_type)}
              - **重要度**：${(ev.importance ?? 0).toFixed(2)}
            </div>
            <button type="button" class="details-toggle" id="toggle-raw">${showRawDetails ? "隐藏技术细节" : "查看技术细节（commit / 路径）"}</button>
            <div class="details-panel" id="raw" style="display:${showRawDetails ? "block" : "none"}">commit: ${esc(ev.primary_sha)}
paths (${(ev.paths || []).length}):
${esc((ev.paths || []).slice(0, 40).join("\n"))}${(ev.paths || []).length > 40 ? "\n…" : ""}</div>
          </div>
        </div>`;
    } else {
      const d = bundle!.facts.decisions.find((x) => x.id === selected!.id)!;
      const narr = narrativeFor(bundle!, "decision_rationale", d.id);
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
          <div class="block">
            <div class="lbl">叙事</div>
            <div class="md">${md(narr || d.decision || "_无叙事_")} </div>
          </div>
          ${
            d.decision && narr
              ? `<div class="block"><div class="lbl">决策摘要</div><div class="md">${md(d.decision)}</div></div>`
              : ""
          }
          <div class="block">
            <div class="lbl">证据（${d.evidence?.length || 0}）</div>
            <ul class="ev-list">
              ${(d.evidence || [])
                .slice(0, 6)
                .map(
                  (e) => `<li>
                <div class="k">${esc(e.kind)} · ${esc(e.ref)}</div>
                <div class="q">${esc(e.quote || "")}</div>
              </li>`
                )
                .join("") || "<li class='q'>无证据</li>"}
            </ul>
            <button type="button" class="details-toggle" id="toggle-raw">${showRawDetails ? "隐藏上下文" : "查看完整上下文"}</button>
            <div class="details-panel" id="raw" style="display:${showRawDetails ? "block" : "none"}">${esc(d.context || "（无）")}</div>
          </div>
        </div>`;
    }
    document.getElementById("modal-x")?.addEventListener("click", closeModal);
    document.getElementById("toggle-raw")?.addEventListener("click", () => {
      showRawDetails = !showRawDetails;
      paintModal();
    });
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
      if (!res.ok) {
        // static file server fallback
        const local = localAnswer(question.trim());
        chat.push({ role: "assistant", content: local.content, sources: local.sources });
      } else {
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
      }
    } catch (e) {
      const local = localAnswer(question.trim());
      chat.push({
        role: "assistant",
        content:
          local.content +
          `\n\n_（AI 接口不可用时已降级为本地检索：${String(e).slice(0, 80)}）_`,
        sources: local.sources,
      });
    } finally {
      asking = false;
      render();
      const box = document.getElementById("chat-msgs");
      if (box) box.scrollTop = box.scrollHeight;
    }
  }

  function localAnswer(q: string): ChatMsg {
    const ql = q.toLowerCase();
    const events = bundle!.facts.events
      .filter(
        (e) =>
          e.title.toLowerCase().includes(ql) ||
          (e.event_type || "").includes(ql) ||
          ql.split(/\s+/).some((t) => t.length > 1 && e.title.toLowerCase().includes(t))
      )
      .slice(0, 5);
    const decisions = bundle!.facts.decisions
      .filter(
        (d) =>
          d.title.toLowerCase().includes(ql) ||
          (d.decision || "").toLowerCase().includes(ql) ||
          ql.split(/\s+/).some(
            (t) =>
              t.length > 1 &&
              (d.title.toLowerCase().includes(t) ||
                (d.decision || "").toLowerCase().includes(t))
          )
      )
      .slice(0, 5);

    if (!events.length && !decisions.length) {
      // default: top story
      const tops = allEvents.slice(0, 5);
      return {
        role: "assistant",
        content:
          `未精确命中「${q}」。以下是按重要度排序的关键事件，可点来源查看：\n\n` +
          tops.map((e) => `- **${e.title}**（${shortDate(e.authored_at)}）`).join("\n"),
        sources: {
          events: tops.map((e) => ({ id: e.id, title: e.title })),
          decisions: [],
        },
      };
    }
    const lines = ["根据本地索引检索到的相关内容：\n"];
    for (const e of events) {
      lines.push(`### 事件：${e.title}\n- 时间：${shortDate(e.authored_at)}\n- 类型：${e.event_type}\n`);
    }
    for (const d of decisions) {
      lines.push(
        `### 决策：${d.title}\n- 状态：${d.status} · 来源：${d.source_type}\n- ${(d.decision || "").slice(0, 200)}\n`
      );
    }
    return {
      role: "assistant",
      content: lines.join("\n"),
      sources: {
        events: events.map((e) => ({ id: e.id, title: e.title })),
        decisions: decisions.map((d) => ({ id: d.id, title: d.title })),
      },
    };
  }

  function render() {
    const events = allEvents.slice(0, showEventCount);
    const head = (bundle!.meta.head || "").slice(0, 8);

    app.innerHTML = `
      <header class="topbar">
        <div class="brand">
          <div class="logo">RC</div>
          <div>
            <h1>项目演进编年史</h1>
            <p>${shortDate(dateRange[0])} → ${shortDate(dateRange[1])} · ${head}</p>
          </div>
        </div>
      </header>

      <main class="main">
        <section class="kpis">
          <div class="kpi"><span>提交</span><strong>${metrics.total_commits ?? "—"}</strong></div>
          <div class="kpi"><span>作者</span><strong>${metrics.total_authors ?? "—"}</strong></div>
          <div class="kpi"><span>关键事件</span><strong>${bundle!.facts.events.length}</strong></div>
          <div class="kpi"><span>决策</span><strong>${bundle!.facts.decisions.length}</strong></div>
        </section>

        ${
          abstract
            ? `<section class="story">
          <div class="label">总览叙事</div>
          <div class="md">${md(abstract)}</div>
        </section>`
            : ""
        }

        <div class="section-head">
          <h2>时间线 · 关键事件</h2>
          <span class="hint">按重要度精选，点击查看说明</span>
        </div>
        <div class="timeline" id="timeline">
          ${events
            .map((ev) => {
              const major = (ev.importance || 0) >= MAJOR_THRESHOLD;
              return `<div class="tl-item${major ? " major" : ""}">
              <div class="tl-card" data-kind="event" data-id="${esc(ev.id)}">
                <div class="tl-meta">
                  <span class="badge date">${shortDate(ev.authored_at)}</span>
                  <span class="badge type">${esc(ev.event_type)}</span>
                  ${major ? '<span class="badge major">重点</span>' : ""}
                </div>
                <div class="tl-title">${esc(ev.title)}</div>
                <div class="tl-summary md">${md(eventSummary(ev))}</div>
              </div>
            </div>`;
            })
            .join("")}
        </div>
        ${
          showEventCount < allEvents.length
            ? `<button type="button" class="show-more" id="more-events">显示更多事件（${allEvents.length - showEventCount}）</button>`
            : ""
        }

        <div class="section-head">
          <h2>关键决策</h2>
          <span class="hint">高置信 / 有证据优先</span>
        </div>
        <div class="decision-list" id="decisions">
          ${topDecisions
            .map(
              (d) => `<div class="dec-card" data-kind="decision" data-id="${esc(d.id)}">
              <div class="title">${esc(d.title)}</div>
              <div class="right">${(d.confidence ?? 0).toFixed(2)}</div>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                <span class="badge ${esc(d.status)}">${esc(d.status)}</span>
                <span class="badge src">${esc(d.source_type)}</span>
              </div>
              <div class="one-liner">${esc(decisionLine(d))}</div>
            </div>`
            )
            .join("")}
        </div>
      </main>

      <aside class="chat">
        <div class="chat-head">
          <h2>AI 问答</h2>
          <p>基于本页编年 facts 与决策证据。请用 <code>repo-chronicle serve</code> 启动以启用模型回答。</p>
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
          ${asking ? `<div class="typing">正在检索并生成回答…</div>` : ""}
        </div>
        <div class="suggests">
          ${SUGGESTIONS.map(
            (s) => `<button type="button" class="suggest" data-q="${esc(s)}">${esc(s)}</button>`
          ).join("")}
        </div>
        <div class="chat-input">
          <textarea id="q" placeholder="例如：最近一次大重构是为了什么？" ${asking ? "disabled" : ""}></textarea>
          <div class="row">
            <span class="hint">Enter 发送 · Shift+Enter 换行</span>
            <button type="button" class="btn-send" id="send" ${asking ? "disabled" : ""}>提问</button>
          </div>
        </div>
      </aside>

      <div class="modal-backdrop" id="backdrop"></div>
      <div class="modal" id="modal" role="dialog" aria-modal="true"></div>
    `;

    // bindings
    document.querySelectorAll("[data-kind]").forEach((el) => {
      el.addEventListener("click", () => {
        const kind = (el as HTMLElement).dataset.kind as "event" | "decision";
        const id = (el as HTMLElement).dataset.id!;
        openItem(kind, id);
      });
    });
    document.getElementById("more-events")?.addEventListener("click", () => {
      showEventCount = Math.min(allEvents.length, showEventCount + 12);
      render();
    });
    document.getElementById("backdrop")?.addEventListener("click", closeModal);
    document.querySelectorAll("[data-q]").forEach((b) => {
      b.addEventListener("click", () =>
        ask((b as HTMLElement).dataset.q || "")
      );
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
