import "./styles.css";
import type { AnimFrame, AnimManifest, Bundle } from "./types";
import { createAnimation } from "./animation";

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

function narrativeFor(bundle: Bundle, slot: string, refId: string | null): string {
  const b = bundle.narrative.blocks.find(
    (x) => x.slot === slot && (x.ref_id ?? null) === refId
  );
  return b?.text || "";
}

function renderGraph(
  el: HTMLElement,
  graph: Bundle["facts"]["graph"],
  highlight?: string
) {
  el.innerHTML = "";
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("width", "100%");
  svg.setAttribute("height", "100%");
  const nodes = graph.nodes.slice(0, 80);
  const W = el.clientWidth || 300;
  const H = el.clientHeight || 180;
  const pos = new Map<string, { x: number; y: number }>();
  nodes.forEach((n, i) => {
    const ang = (i / Math.max(nodes.length, 1)) * Math.PI * 2;
    pos.set(n.id, {
      x: W / 2 + Math.cos(ang) * (W * 0.35),
      y: H / 2 + Math.sin(ang) * (H * 0.35),
    });
  });
  for (const e of graph.edges.slice(0, 120)) {
    const a = pos.get(e.source);
    const b = pos.get(e.target);
    if (!a || !b) continue;
    const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
    line.setAttribute("x1", String(a.x));
    line.setAttribute("y1", String(a.y));
    line.setAttribute("x2", String(b.x));
    line.setAttribute("y2", String(b.y));
    line.setAttribute("class", "edge-line");
    if (highlight && (e.source === highlight || e.target === highlight)) {
      line.setAttribute("stroke", "#3dd68c");
      line.setAttribute("stroke-width", "2");
    }
    svg.appendChild(line);
  }
  for (const n of nodes) {
    const p = pos.get(n.id)!;
    const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    c.setAttribute("cx", String(p.x));
    c.setAttribute("cy", String(p.y));
    c.setAttribute("r", n.id === highlight ? "5" : "3");
    c.setAttribute("class", "node-dot");
    if (n.id === highlight) c.setAttribute("fill", "#3dd68c");
    svg.appendChild(c);
  }
  el.appendChild(svg);
}

async function main() {
  const app = document.getElementById("app")!;
  // data may live beside dist or at root when serving export dir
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
      /* try next */
    }
  }
  if (!bundle) {
    app.innerHTML = `<div class="panel" style="grid-column:1/-1;padding:40px">
      <h1>repo-chronicle</h1>
      <p>未找到 <code>chronicle.bundle.json</code>。请先：</p>
      <pre>repo-chronicle export --out ./report-data
# 将 bundle 与 animation 复制到 report/dist 旁后 serve</pre>
    </div>`;
    return;
  }

  const manifest = await loadJSON<AnimManifest>(base + bundle.animation.manifest);
  const frames = await loadFrames(base + bundle.animation.frames);

  app.innerHTML = `
    <header>
      <h1>repo-chronicle <span class="badge fact">facts</span><span class="badge narr">narrative</span></h1>
      <div class="meta">head ${bundle.meta.head.slice(0, 8)} · ${bundle.facts.metrics.total_commits} commits · ${bundle.facts.metrics.total_authors} authors</div>
    </header>
    <aside class="panel" id="timeline"><h2>编年时间线</h2></aside>
    <main id="stage">
      <canvas id="canvas"></canvas>
      <div id="controls">
        <button id="btn-play">Play</button>
        <button id="btn-pause">Pause</button>
        <label>Speed <select id="speed"><option>0.5</option><option selected>1</option><option>2</option><option>4</option></select></label>
        <input id="scrub" type="range" min="0" max="${manifest.t1}" value="0" />
        <span id="tick" class="meta">t=0</span>
      </div>
    </main>
    <aside class="panel" id="list"><h2>决策 / 列表</h2></aside>
    <section id="detail"></section>
  `;

  const tlEl = app.querySelector("#timeline")!;
  for (const ep of bundle.facts.epochs) {
    const div = document.createElement("div");
    div.className = "epoch";
    const narr = narrativeFor(bundle, "epoch_summary", ep.id);
    div.innerHTML = `<div><span class="badge fact">${ep.id}</span> ${ep.start.slice(0, 10)} → ${ep.end.slice(0, 10)} · ${ep.commit_count} commits</div>
      ${narr ? `<div class="badge narr">narrative</div><div style="font-size:12px;color:#9aa8bc;margin-top:4px">${narr}</div>` : ""}`;
    tlEl.appendChild(div);
    for (const eid of ep.event_ids.slice(0, 30)) {
      const ev = bundle.facts.events.find((e) => e.id === eid);
      if (!ev) continue;
      const e = document.createElement("div");
      e.className = "event";
      e.dataset.eventId = ev.id;
      e.innerHTML = `<span class="badge fact">${ev.event_type}</span>${ev.title}`;
      e.onclick = () => openDetail("event", ev.id);
      tlEl.appendChild(e);
    }
  }

  const listEl = app.querySelector("#list")!;
  const abstract = narrativeFor(bundle, "repo_abstract", null);
  if (abstract) {
    const box = document.createElement("div");
    box.className = "item";
    box.innerHTML = `<span class="badge narr">repo_abstract</span><div style="font-size:13px">${abstract}</div>`;
    listEl.appendChild(box);
  }
  for (const d of bundle.facts.decisions.slice(0, 40)) {
    const item = document.createElement("div");
    item.className = "item";
    item.innerHTML = `<span class="badge status-${d.status}">${d.status}</span>
      <span class="badge fact">${d.source_type}</span>
      <div>${d.title}</div>
      <div style="font-size:11px;color:#9aa8bc">confidence ${d.confidence}</div>`;
    item.onclick = () => openDetail("decision", d.id);
    listEl.appendChild(item);
  }

  const detail = app.querySelector("#detail") as HTMLElement;
  function openDetail(kind: "event" | "decision", id: string) {
    detail.classList.add("open");
    if (kind === "event") {
      const ev = bundle!.facts.events.find((e) => e.id === id)!;
      const narr = narrativeFor(bundle!, "event_story", id);
      detail.innerHTML = `
        <div class="close" id="detail-close">关闭</div>
        <h3><span class="badge fact">event</span> ${ev.title}</h3>
        <div class="cols">
          <div class="facts-box">
            <h4>Facts</h4>
            <div>id: ${ev.id}</div>
            <div>sha: ${ev.primary_sha}</div>
            <div>at: ${ev.authored_at}</div>
            <div>paths: ${ev.paths.length}</div>
            <pre>${ev.paths.slice(0, 30).join("\n")}</pre>
            <div id="graph"></div>
          </div>
          <div class="narr-box">
            <h4>Narrative</h4>
            <p>${narr || "（无叙事块）"}</p>
          </div>
        </div>`;
      renderGraph(
        detail.querySelector("#graph") as HTMLElement,
        bundle!.facts.graph,
        id
      );
      anim.seekEvent(id);
      document.querySelectorAll(".event").forEach((el) => {
        el.classList.toggle("active", (el as HTMLElement).dataset.eventId === id);
      });
    } else {
      const d = bundle!.facts.decisions.find((x) => x.id === id)!;
      const narr = narrativeFor(bundle!, "decision_rationale", id);
      detail.innerHTML = `
        <div class="close" id="detail-close">关闭</div>
        <h3><span class="badge fact">decision</span> ${d.title}</h3>
        <div class="cols">
          <div class="facts-box">
            <h4>Facts + Evidence</h4>
            <div><span class="badge status-${d.status}">${d.status}</span> ${d.source_type} · ${d.confidence}</div>
            <pre>${d.decision}</pre>
            <pre>${(d.evidence || []).map((e) => `[${e.kind}] ${e.ref}: ${e.quote}`).join("\n")}</pre>
            <div id="graph"></div>
          </div>
          <div class="narr-box">
            <h4>Narrative</h4>
            <p>${narr || "（无叙事块）"}</p>
            <h4>Context (fact)</h4>
            <pre>${d.context || ""}</pre>
          </div>
        </div>`;
      renderGraph(
        detail.querySelector("#graph") as HTMLElement,
        bundle!.facts.graph,
        id
      );
    }
    detail.querySelector("#detail-close")!.addEventListener("click", () => {
      detail.classList.remove("open");
    });
  }

  const canvas = document.getElementById("canvas") as HTMLCanvasElement;
  const tickEl = document.getElementById("tick")!;
  const scrub = document.getElementById("scrub") as HTMLInputElement;
  const anim = createAnimation(canvas, manifest, frames, (t) => {
    tickEl.textContent = `t=${t}`;
    scrub.value = String(t);
  });

  document.getElementById("btn-play")!.onclick = () => anim.play();
  document.getElementById("btn-pause")!.onclick = () => anim.pause();
  document.getElementById("speed")!.addEventListener("change", (e) => {
    anim.setSpeed(Number((e.target as HTMLSelectElement).value));
  });
  scrub.addEventListener("input", () => anim.seek(Number(scrub.value)));
}

main().catch((err) => {
  console.error(err);
  document.body.innerHTML = `<pre style="color:#f07178;padding:20px">${String(err)}</pre>`;
});
