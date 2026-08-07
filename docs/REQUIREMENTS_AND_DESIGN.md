# repo-chronicle — 代码演进编年史  
## 产品需求说明与系统设计文档

| 属性 | 值 |
|------|-----|
| 文档版本 | **v0.2.0**（对齐锁定） |
| 状态 | 已对齐 · 进入分阶段实现 |
| 产品名 | **repo-chronicle** |
| 许可证 | **Apache License 2.0** |
| 工作区 | `repo_spring_and_autumn_annals` |
| 更新日期 | 2026-08-07 |
| 语言 | 中文 |

> v0.1 调研矩阵与领域空白结论仍有效，见文末「附录：调研摘要保留」。  
> 本文 v0.2 按用户对齐决策重写需求边界、架构与交付标准——**目标是真正可用的产品，而非 MVP 演示**。

---

# 对齐决策（已锁定）

| # | 决策 | 选择 | 含义 |
|---|------|------|------|
| D1 | 数据源 | 本地 Git 为主；**PR/Issue 默认开启**（可关） | 默认平台：**GitHub + GitCode**；统一规范化模型，可扩展其他平台 |
| D2 | 叙事 | **默认启用 LLM** 写叙事 | 固定模板槽位；严格区分 **确定性/结构化数据** 与 **LLM 非确定性文本** |
| D3 | Agent 接口 | **仅 Skill** | 提供 Skill 可调用的 **CLI 工具**；其他宿主按文档集成工具调用，**不做 MCP 一等交付** |
| D4 | 可视化 | **可交互完整报告** | 时间线、列表、图谱、溯源、详情浮窗；**必须含 Gource 级演进动画**（GSAP 等） |
| D5 | 范围 | **完整产品** | 含 Lore 式向前写、完整规划与任务跟踪；非 MVP 砍刀版 |
| D6 | 命名/许可 | `repo-chronicle` / **Apache-2.0** | CLI、包名、Skill 名统一 |

---

# 一、需求说明（Requirements Specification）

## 1. 项目背景与目标

### 1.1 背景

Git 历史是机构记忆的载体，但对人类与 AI Agent 都不友好：人类面对流水账或「好看但不可问」的动画；Agent 能改代码却难系统回答「为何长成这样」。领域内存在可视化（Gource）、代码年龄（git-of-theseus）、决策协议（Lore）、仓库智能（Repowise）等碎片，缺少 **编年叙事 + 证据锚定决策 + 可交互报告（含演进动画）+ Skill 可调用工具** 的一体化产品。

### 1.2 用户初始愿望（完整保留）

> 我希望从 git 提交记录和文件变更当中，可视化出项目的代码演进编年史，并封装成工具，支持以 skill 的方式，让其他 agent 来调用，从项目本身的提交历史当中，了解项目的开发历史、历史的决策以及相关的背景和原因。

### 1.3 产品目标

| ID | 目标 |
|----|------|
| G1 | 从本地 Git（+ 默认平台 PR/Issue）构建**可查询、可溯源**的代码演进编年史 |
| G2 | 默认用 LLM 生成**高质量分章叙事**，且页面与 API 中**结构数据与生成文本可区分** |
| G3 | 交付**可交互报告站点**（时间线 / 列表 / 图谱 / 溯源 / 浮窗详情 / **Gource 级动画**） |
| G4 | 以 **Agent Skill + CLI 工具** 供其他 Agent 调用（无 MCP 一等交付） |
| G5 | 支持 **Lore 风格决策向前写入**，改善未来历史可挖性 |
| G6 | 本地优先、增量索引、Apache-2.0 开源、真正可日常使用 |

### 1.4 非目标

- 不交付 MCP Server 作为一等产品形态（宿主可自行包装 CLI）。  
- 不做 Sourcegraph 级跨仓企业搜索。  
- 不强制用户改用某种 commit 规范（识别 + 可选辅助写入）。  
- 不把 LLM 输出伪装成已验证事实。  
- 不绑定单一云厂商 LLM（OpenAI 兼容 + 本地 Ollama 等）。

---

## 2. 目标用户与核心场景

| 角色 | 场景 |
|------|------|
| 开发者 / 维护者 | 打开交互报告理解仓库演进；动画演示；钻取决策 |
| Tech Lead | Onboarding、重构前查 why、评审引用证据 |
| AI Agent 使用者 | 通过 Skill 调 CLI 获取 overview / why / timeline / path history |
| 开源维护者 | 导出报告、对外讲项目故事 |
| 多平台团队 | GitHub / GitCode 的 PR/Issue 统一进分析层 |

---

## 3. 功能需求

### 3.1 Must（完整产品必须全部交付）

| ID | 功能 | 说明 |
|----|------|------|
| F1 | Git 抽取与增量索引 | commits、文件变更、作者、trailer；SQLite；HEAD 增量 |
| F2 | 平台适配层 | **GitHub、GitCode** 默认；PR/Issue/Review 拉入；**统一 Canonical 模型**；可关；可扩展 |
| F3 | 编年史构建 | Epochs / Events / 统计事实；可配置锚点（tag、日期） |
| F4 | 决策挖掘 | ADR、Lore trailer、inline 标记、commit 正文、PR 讨论、（可选）LLM 推断 |
| F5 | 证据与置信度 | 每条决策/关键论绑定证据；`verified \| fuzzy \| inferred` |
| F6 | **双通道叙事包** | `facts`（确定性）+ `narrative`（LLM，固定模板槽位） |
| F7 | **交互报告** | 时间线、列表、可视化图谱、溯源边、详情浮窗；本地 `serve` / 静态导出 |
| F8 | **Gource 级动画** | 目录树/文件叶 + 开发者活动时间回放；可播放/暂停/变速/跳转；与事件联动 |
| F9 | CLI 工具集 | `init` `update` `query` `export` `serve` `commit`（Lore 辅助）等，**JSON 稳定输出** |
| F10 | Agent Skill | `repo-chronicle` SKILL.md + scripts；指导其他平台如何调 CLI |
| F11 | Lore 向前写 | 解析 + `repo-chronicle commit` 引导 Constraint/Rejected/Directive 等 |
| F12 | 配置与隐私 | `.repo-chronicle.toml`；平台 token 本地；可关平台/LLM；审计日志可选 |
| F13 | 质量与文档 | 测试、样例仓、用户手册、集成指南、Apache-2.0 |

### 3.2 Should

| ID | 功能 |
|----|------|
| S1 | 本地语义检索（可选 embedding） |
| S2 | 决策 staleness（文件新 commit vs 决策时间） |
| S3 | 代码年龄 cohort 图（theseus 风格） |
| S4 | monorepo path 范围 / `.chronicleignore` |
| S5 | 贡献者与 bus-factor 视图 |

### 3.3 Could

| ID | 功能 |
|----|------|
| C1 | 更多平台（GitLab、Gitee、Bitbucket） |
| C2 | IDE 浅集成 |
| C3 | CI 注释「相关历史决策」 |
| C4 | 动画视频导出（ffmpeg） |

---

## 4. 非功能需求

| 类别 | 要求 |
|------|------|
| 性能 | 中型仓（≤5k commits）冷索引无 LLM &lt; 3 min；增量 &lt; 20s；报告首屏 &lt; 3s（本地） |
| 大仓 | ≥50k commits 支持采样/分片；动画层用预计算关键帧，避免浏览器卡死 |
| 隐私 | 默认读本地 git；平台/LLM 显式配置；不上传整仓除非用户启用 |
| 确定性 | 同一 git HEAD + 同一配置下，**facts 层可复现**；narrative 层可缓存/可重生成 |
| 兼容 | macOS/Linux 一等；Windows 支持；Python 3.11+（uv）；Node 用于报告前端 |
| 许可 | 运行时依赖兼容 Apache-2.0 分发；禁止把 AGPL 编入核心必选路径 |
| 可靠性 | 索引可 rebuild；LLM 失败降级为 facts-only 报告 |
| 可扩展 | Provider 插件接口：`GitPlatformProvider`、`NarrativeProvider` |

---

## 5. 约束与假设

- 真相源：本地 `.git` 不可变对象；平台数据为增强层。  
- 不 rewrite 用户历史（Lore 只影响**新** commit）。  
- 用户提供 LLM API（或本地模型）与可选平台 Token。  
- Skill 宿主支持 Agent Skills 开放标准或可手动安装。

---

## 6. 成功标准与验收

| 指标 | 标准 |
|------|------|
| 端到端 | 在样例仓 `init → update → serve` 得到完整交互报告（含动画） |
| 双通道 | 报告与 JSON 中 facts / narrative 字段可机器区分；inferred 可见 |
| 平台 | GitHub 与 GitCode 至少各有 fixture/集成测试路径；Canonical 模型统一 |
| Agent | Skill 指引下，Agent 仅用 CLI 完成 overview / why / timeline / path 四类查询 |
| 动画 | 可连续播放演进；可跳到某 Event；性能在样例仓流畅（≥30fps 目标，可降采样） |
| Lore | 可解析 trailer；`commit` 子命令可生成合规 message |
| 许可 | LICENSE Apache-2.0；依赖扫描无强制 AGPL |
| 回归 | `uv run pytest` 与前端 build 通过 |

---

# 二、实现设计文档（Implementation Design）

## 1. 系统架构

```
┌──────────────────────────────────────────────────────────────────────────┐
│  Humans: Interactive Report (Vite + GSAP)                                 │
│  Timeline · Lists · Graph · Provenance · Detail Modal · Gource Animation │
└─────────────────────────────────┬────────────────────────────────────────┘
                                  │ static data + optional local API
┌─────────────────────────────────┴────────────────────────────────────────┐
│  Agents: Skill (SKILL.md)  →  CLI tools (repo-chronicle … --json)        │
└─────────────────────────────────┬────────────────────────────────────────┘
                                  │
┌─────────────────────────────────┴────────────────────────────────────────┐
│  Application                                                              │
│  IndexPipeline · ChronicleBuilder · DecisionEngine · NarrativeComposer    │
│  ReportExporter · LoreCommitAssistant                                     │
└─────────────────────────────────┬────────────────────────────────────────┘
                                  │
┌─────────────────────────────────┴────────────────────────────────────────┐
│  Canonical Data Layer (SQLite + export JSON bundles)                      │
│  commits · file_changes · pull_requests · issues · decisions · epochs …  │
└───────┬─────────────────────────────┬────────────────────────────────────┘
        │                             │
┌───────▼─────────┐         ┌─────────▼────────────────────────────────────┐
│ Local Git       │         │ Platform Providers (default on)               │
│ Extractor       │         │ GitHubProvider · GitCodeProvider · (ext…)     │
│ (read-only)     │         │ → normalize to Canonical PR/Issue/Review      │
└─────────────────┘         └──────────────────────────────────────────────┘
        │                             │
        └────────── optional LLM NarrativeProvider (templated slots) ───────┘
```

### 1.1 设计原则

1. **Canonical first**：所有平台写入同一 schema，分析只依赖 Canonical。  
2. **Facts ≠ Narrative**：导出与 UI 分栏/分字段；LLM 不得覆盖 facts。  
3. **Skill-first tools**：CLI 是唯一 Agent 契约；Skill 描述如何调用。  
4. **报告是一等交付**：动画与交互不是附属 demo。  
5. **向前写 + 向后挖**：Lore 写入与历史挖掘同等重要。

---

## 2. 技术选型

| 层 | 选型 | 理由 |
|----|------|------|
| 核心语言 | Python 3.11+ / **uv** | 与环境一致；Git/数据/CLI 成熟 |
| 包名/CLI | `repo-chronicle` | 对齐 D6 |
| Git | subprocess 批量 `git log` + 可选 pygit2 | 可控、易增量；热路径可优化 |
| Store | SQLite | 本地、零运维 |
| HTTP 客户端 | httpx | GitHub/GitCode API |
| LLM | OpenAI 兼容 API + Ollama | 默认开、可换 |
| 报告前端 | **Vite + TypeScript + GSAP** | 用户指定参考 gsap-skills；时间线/动画一等 |
| 图谱 | 预计算图 JSON + canvas/SVG（如 force 简化布局） | 避免过重运行时 |
| 测试 | pytest + 前端 vitest/playwright（关键路径） | 可自动化验收 |
| 许可 | Apache-2.0 | D6 |

**GSAP 使用约定**（参考 [greensock/gsap-skills](https://github.com/greensock/gsap-skills)）：

- 复杂序列用 **Timeline**，标签对应 Epoch/Event。  
- 动画数据与渲染分离：Python 预计算 `animation_frames` / scene graph 关键帧。  
- 注意 cleanup、减少 layout thrash（gsap-performance 技能要点）。

---

## 3. 核心数据模型

### 3.1 Canonical 跨平台实体

```text
CanonicalActor     { id, display_name, username, email?, platform }
CanonicalRepoRef   { platform, owner, name, remote_url? }
CanonicalIssue     { id, number, title, body, state, labels[],
                     author, created_at, closed_at, url, platform }
CanonicalPullRequest {
  id, number, title, body, state, draft, author,
  base_ref, head_ref, commits[], issue_refs[],
  reviews[]: { author, state, body, submitted_at },
  merged_at, url, platform, linked_commit_shas[]
}
```

Git 本地：

```text
CommitRecord, FileChange, Trailer
```

分析层：

```text
Epoch, Event, Decision, Evidence, NarrativeBlock, AnimationKeyframe
```

### 3.2 双通道内容模型（关键）

```json
{
  "version": 1,
  "meta": { "head": "...", "generated_at": "...", "config_hash": "..." },
  "facts": {
    "epochs": [ { "id", "start", "end", "commit_count", "top_paths", "event_ids" } ],
    "events": [ { "id", "primary_sha", "paths", "stats", "linked_pr_ids" } ],
    "decisions": [ { "id", "status", "confidence", "evidence": [] } ],
    "metrics": { "total_commits", "authors", "date_range" }
  },
  "narrative": {
    "provider": "openai|ollama|none",
    "template_version": "1.0",
    "blocks": [
      {
        "slot": "epoch_summary",
        "ref_id": "epoch-0",
        "text": "LLM 生成…",
        "inputs_hash": "sha256 of facts subset",
        "model": "…",
        "generated_at": "…"
      }
    ]
  },
  "animation": {
    "duration_ms": 120000,
    "nodes": [],
    "frames_index": "animation/frames.bin.json"
  }
}
```

**模板槽位（固定）示例**：

| slot | 输入（仅 facts） | 输出约束 |
|------|------------------|----------|
| `repo_abstract` | metrics + 首末 epoch | ≤120 字，不得编造日期/sha |
| `epoch_summary` | epoch facts + event titles | 必须点名至少 1 个 event id |
| `event_story` | event + linked PRs + paths | 不得引入 evidence 外结论 |
| `decision_rationale` | decision + evidence quotes | 复述 evidence，可润色不可加事实 |
| `closing` | 全局 metrics | 展望性语言允许，标为 narrative |

### 3.3 SQLite 表（摘要）

`commits`, `commit_files`, `trailers`, `platform_actors`, `issues`, `pull_requests`, `pr_reviews`, `pr_commit_links`, `epochs`, `events`, `decisions`, `evidence`, `narrative_blocks`, `index_meta`, `animation_meta`。

---

## 4. 主要模块

| 模块 | 职责 |
|------|------|
| `git.extractor` | 批量抽取、增量、trailer 解析 |
| `platforms.base` | Provider 接口 |
| `platforms.github` / `platforms.gitcode` | API → Canonical |
| `store` | SQLite CRUD、迁移 |
| `analyze.epochs` / `events` / `hotspots` | 分期与事件 |
| `analyze.decisions` | 多源决策 + 证据 |
| `narrative.composer` | 填槽：facts 打包 → LLM → 校验 → 缓存 |
| `lore` | 读/写 trailer 辅助 |
| `export.bundle` | 生成报告数据包 |
| `report` 前端 | 交互 UI + GSAP 动画 |
| `cli` | 稳定 JSON 契约 |
| `skill` | SKILL.md + scripts |

### 4.1 平台 Provider 接口

```python
class GitPlatformProvider(Protocol):
    name: str  # "github" | "gitcode"
    def detect(self, repo_path: Path) -> CanonicalRepoRef | None: ...
    def list_pull_requests(self, ref: CanonicalRepoRef, since: datetime | None) -> list[CanonicalPullRequest]: ...
    def list_issues(self, ref: CanonicalRepoRef, since: datetime | None) -> list[CanonicalIssue]: ...
```

远程探测：`git remote -v` 解析 host（`github.com` / `gitcode.com` 等）。

### 4.2 动画管线（Gource 级）

1. **离线**：按时间序扫描 path 增删改 → 构建目录树状态序列；采样为关键帧（例如每 N commit 或每时间桶）。  
2. **导出**：`animation/manifest.json` + 压缩帧或增量 patch。  
3. **在线**：GSAP timeline 驱动插值；开发者「粒子」移向活跃文件；Event 处打 label 可 seek。  
4. **联动**：点击 Event → seek 动画 + 打开详情浮窗 + 高亮图谱节点。

---

## 5. Agent 接口（Skill + CLI Tools）

### 5.1 CLI 契约（Skill 调用面）

| 命令 | 用途 |
|------|------|
| `repo-chronicle init [--path]` | 初始化配置与全量索引 |
| `repo-chronicle update` | 增量 git + 平台 |
| `repo-chronicle query overview --json` | 总览 |
| `repo-chronicle query timeline --json` | 时间线 |
| `repo-chronicle query why --path\|--q --json` | 决策/原因 |
| `repo-chronicle query history --path --json` | 路径演进 |
| `repo-chronicle query search --text --json` | 搜索 |
| `repo-chronicle export report --out dir` | 导出交互报告数据 |
| `repo-chronicle serve [--port]` | 本地报告 |
| `repo-chronicle commit --assist` | Lore 辅助写 message |
| `repo-chronicle rebuild` | 重建索引 |

所有 `query`/`export` 机器接口：**stdout JSON，非 0 退出码表示失败**；`--json` 为 Agent 默认。

### 5.2 Skill 布局

```
skills/repo-chronicle/
  SKILL.md
  scripts/  # 薄封装 CLI
  references/CLI.md
  references/INTEGRATION.md  # 其他平台如何集成工具调用
```

**不做 MCP**；`INTEGRATION.md` 说明：任何 Agent 只要能执行 shell/工具调用，按 CLI 表集成即可。

---

## 6. 实现路线图（产品级 · 非 MVP）

详见 `docs/PRODUCT_ROADMAP.md`（进度跟踪主文档）。摘要：

| 阶段 | 名称 | 核心交付 | 验收命令（摘要） |
|------|------|----------|------------------|
| **P0** | 地基 | 包结构、Canonical 模型、Git 抽取、SQLite、CLI 骨架 | `uv run pytest tests/p0 -q` |
| **P1** | 平台层 | GitHub + GitCode Provider、统一入库、配置 | `uv run pytest tests/p1 -q` |
| **P2** | 分析层 | Epoch/Event/Decision/Evidence、Lore 解析 | `uv run pytest tests/p2 -q` |
| **P3** | 叙事层 | 模板槽位 + 默认 LLM + 缓存 + 降级 | `uv run pytest tests/p3 -q` |
| **P4** | 报告数据 | export bundle、facts/narrative/animation 清单 | `uv run pytest tests/p4 -q` |
| **P5** | 交互报告 | Vite UI：时间线/列表/图谱/溯源/浮窗 | `pnpm -C report build` |
| **P6** | Gource 动画 | 预计算 + GSAP 回放与 Event 联动 | 手动+自动化烟雾：`pnpm -C report test` |
| **P7** | Skill 与 Lore 写 | SKILL.md、commit assist、集成文档 | Skill 契约测试 + CLI e2e |
| **P8** | 硬化 | 大仓策略、文档、样例、发布准备 | 全量 `pytest` + build + 手册检查 |

各阶段独立可验证、可回滚；进度在 `PRODUCT_ROADMAP.md` 与 `.agent/repo-chronicle-product/plan.md` 同步更新。

---

## 7. 风险与缓解

| 风险 | 缓解 |
|------|------|
| LLM 幻觉 | 槽位仅喂 facts；输出校验；UI 标记 narrative |
| GitCode API 差异 | Provider 隔离 + Canonical；契约测试 |
| 动画性能 | 采样帧、WebWorker、LOD、限路径数 |
| 平台 Token/限流 | 缓存、分页、退避、可关 |
| 范围膨胀 | 路线图阶段门禁；非目标列表 |
| AGPL 污染 | 依赖审查；核心自研 |

---

## 8. 推荐目录结构

```
repo_spring_and_autumn_annals/
├── LICENSE                          # Apache-2.0
├── README.md
├── AGENTS.md
├── pyproject.toml
├── docs/
│   ├── REQUIREMENTS_AND_DESIGN.md   # 本文
│   ├── PRODUCT_ROADMAP.md           # 进度跟踪
│   └── adr/
├── src/repo_chronicle/
│   ├── __init__.py
│   ├── cli.py
│   ├── config.py
│   ├── git/
│   ├── platforms/
│   │   ├── base.py
│   │   ├── github.py
│   │   └── gitcode.py
│   ├── store/
│   ├── analyze/
│   ├── narrative/
│   ├── lore/
│   ├── export/
│   └── animation/
├── report/                          # Vite + GSAP 前端
│   ├── package.json
│   └── src/
├── skills/repo-chronicle/
├── tests/
│   ├── fixtures/
│   ├── p0/ … p7/
│   └── e2e/
├── .repo-chronicle.toml.example
└── .gitignore
```

运行时索引：`.repo-chronicle/`（gitignore）。

---

# 三、与用户对齐确认（已关闭）

用户已确认 D1–D6（见文首）。后续仅在**新的产品分叉决策**时再升级问题；实现细节由路线图阶段内解决。

---

# 附录：调研摘要保留（v0.1 精华）

仍成立的结论：

- Gource / theseus / Githru → 可视化与指标灵感，非完整产品。  
- Lore Decision Shadow + ADR → 决策模型。  
- Repowise 多源 why → 借鉴思想，自研实现避 AGPL。  
- Agent Skills 开放标准 → Skill 封装。  
- **缺口**仍是：编年叙事 + 证据决策 + 交互报告（含动画）+ Skill 工具 的一体化。

差异化不变：**让人类看见演进，让 Agent 查得到「当时为什么」——以 repo-chronicle 交付。**
