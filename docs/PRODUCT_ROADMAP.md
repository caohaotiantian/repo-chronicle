# repo-chronicle 产品路线图与任务跟踪

| 字段 | 值 |
|------|-----|
| 产品 | repo-chronicle |
| 文档 | 与 `REQUIREMENTS_AND_DESIGN.md` v0.2 同步 |
| 工作计划 | `.agent/repo-chronicle-product/plan.md` |
| 更新规则 | 每完成一阶段：改状态、填完成日期、附验收命令输出摘要 |

## 状态图例

| 状态 | 含义 |
|------|------|
| `todo` | 未开始 |
| `doing` | 进行中 |
| `blocked` | 阻塞 |
| `done` | 验收通过 |
| `deferred` | 有意推迟（需记原因） |

---

## 总览

| 阶段 | 名称 | 状态 | 目标完成 | 实际完成 | 验收 |
|------|------|------|----------|----------|------|
| P0 | 地基：模型 + Git + Store + CLI | `done` | 2026-08-07 | 2026-08-07 | `pytest tests/p0` 5 passed; accept_cli_fixture OK |
| P1 | 平台：GitHub + GitCode Canonical | `done` | 2026-08-07 | 2026-08-07 | `pytest tests/p1` 6 passed (mock); 随 init/update 同步 |
| P2 | 分析：Epoch/Event/Decision/Lore 读 | `done` | 2026-08-07 | 2026-08-07 | pytest 全量 17 passed；jiuwenswarm 200 commits init ~0.7s |
| P3 | 叙事：模板槽位 + 默认 LLM | `done` | 2026-08-07 | 2026-08-07 | tests/p3；无 Key 时规则降级 |
| P4 | 导出：报告数据 bundle + 动画帧清单 | `done` | 2026-08-07 | 2026-08-07 | tests/p4；export/serve CLI |
| P5 | 交互报告 UI | `done` | 2026-08-07 | 2026-08-07 | report build + 时间线/列表/图谱/浮窗 |
| P6 | Gource 级 GSAP 动画 | `done` | 2026-08-07 | 2026-08-07 | GSAP timeline + seek Event |
| P7 | Skill + Lore 写 + 集成文档 | `done` | 2026-08-07 | 2026-08-07 | Skill + INTEGRATION + commit --assist dry-run |
| P8 | 硬化与发布准备 | `todo` | — | — | 全量 gates |

---

## P0 — 地基

**目标**：可安装的 Python 包；从本地 git 抽 commit/文件变更入库；CLI 可 `init`/`update`/`query overview`。

| ID | 任务 | 状态 | 备注 |
|----|------|------|------|
| P0-1 | Apache-2.0 LICENSE、README、AGENTS.md、gitignore | `done` | |
| P0-2 | uv + pyproject：包名 `repo-chronicle`，入口 CLI | `done` | |
| P0-3 | Canonical / 领域 dataclass 模型 | `done` | |
| P0-4 | SQLite schema v1 | `done` | |
| P0-5 | Git extractor（批量 log + numstat + trailers） | `done` | |
| P0-6 | 增量索引（记录 last sha） | `done` | |
| P0-7 | CLI：init / update / rebuild / query overview --json | `done` | |
| P0-8 | 测试：临时 git fixture + accept 脚本 | `done` | |

**Accept**：`uv run pytest tests/p0 -q` 退出 0。

---

## P1 — 平台层

**目标**：GitHub、GitCode 拉取 PR/Issue → Canonical → SQLite；默认开启、可配置关闭。

| ID | 任务 | 状态 |
|----|------|------|
| P1-1 | `GitPlatformProvider` 协议与注册表 | `done` |
| P1-2 | remote 探测（github.com / gitcode.com） | `done` |
| P1-3 | GitHub provider（REST，token 环境变量） | `done` |
| P1-4 | GitCode provider | `done` |
| P1-5 | 规范化入库与去重 | `done` |
| P1-6 | 配置项 + 关闭开关 | `done` |
| P1-7 | 契约测试（httpx mock） | `done` |

**Accept**：`uv run pytest tests/p1 -q`。

---

## P2 — 分析层

| ID | 任务 | 状态 |
|----|------|------|
| P2-1 | Epoch 分割启发式 | `done` |
| P2-2 | Event 检测 | `done` |
| P2-3 | 决策挖掘（ADR/trailer/commit/PR） | `done` |
| P2-4 | Evidence 绑定与 status | `done` |
| P2-5 | Lore trailer 解析完整词汇 | `done` |
| P2-6 | query：timeline / why / history / search | `done` |

**Accept**：`uv run pytest tests/p2 -q`。

---

## P3 — 叙事层

| ID | 任务 | 状态 |
|----|------|------|
| P3-1 | 固定模板槽位定义与校验器 | `todo` |
| P3-2 | NarrativeProvider（OpenAI 兼容 + Ollama） | `todo` |
| P3-3 | inputs_hash 缓存 | `todo` |
| P3-4 | LLM 失败降级 facts-only | `todo` |
| P3-5 | 默认启用配置 | `todo` |

**Accept**：`uv run pytest tests/p3 -q`（含 mock LLM）。

---

## P4 — 导出与动画数据

| ID | 任务 | 状态 |
|----|------|------|
| P4-1 | `chronicle.bundle.json`（facts + narrative） | `todo` |
| P4-2 | 动画场景图/关键帧预计算 | `todo` |
| P4-3 | export report 目录结构 | `todo` |
| P4-4 | serve 静态文件 | `todo` |

**Accept**：`uv run pytest tests/p4 -q`。

---

## P5 — 交互报告 UI

| ID | 任务 | 状态 |
|----|------|------|
| P5-1 | Vite+TS 工程 | `todo` |
| P5-2 | 时间线视图 | `todo` |
| P5-3 | 列表与过滤 | `todo` |
| P5-4 | 图谱视图 | `todo` |
| P5-5 | 溯源关联高亮 | `todo` |
| P5-6 | 详情浮窗 | `todo` |
| P5-7 | facts / narrative 视觉区分 | `todo` |

**Accept**：`pnpm -C report build`。

---

## P6 — Gource 级动画

| ID | 任务 | 状态 |
|----|------|------|
| P6-1 | 帧数据加载与目录树渲染 | `todo` |
| P6-2 | GSAP timeline 播放/暂停/变速 | `todo` |
| P6-3 | 开发者活动可视化 | `todo` |
| P6-4 | 与 Event seek 联动 | `todo` |
| P6-5 | 性能：采样、降载 | `todo` |
| P6-6 | 参考 gsap-skills 模式整理内部约定 | `todo` |

**Accept**：自动化烟雾 + 人工检查样例仓流畅回放。

---

## P7 — Skill 与 Lore 写

| ID | 任务 | 状态 |
|----|------|------|
| P7-1 | `skills/repo-chronicle/SKILL.md` | `todo` |
| P7-2 | scripts 封装 | `todo` |
| P7-3 | INTEGRATION.md（非 MCP 集成指南） | `todo` |
| P7-4 | `commit --assist` Lore 写入 | `todo` |
| P7-5 | e2e：fixture 仓全流程 | `todo` |

**Accept**：e2e + skill frontmatter 校验。

---

## P8 — 硬化与发布

| ID | 任务 | 状态 |
|----|------|------|
| P8-1 | 大仓策略与基准 | `todo` |
| P8-2 | 用户文档完善 | `todo` |
| P8-3 | 依赖许可检查 | `todo` |
| P8-4 | 版本与变更日志 | `todo` |
| P8-5 | 样例报告截图/录屏说明 | `todo` |

**Accept**：全量 gates 绿。

---

## 变更日志（路线图本身）

| 日期 | 变更 |
|------|------|
| 2026-08-07 | 初版：对齐 D1–D6，九阶段产品路线 |
| 2026-08-07 | 计划双评审 → 补全 docs/contracts/*；P0 验收通过；进入 P1 |
| 2026-08-07 | P0–P7 实现与提交；jiuwenswarm 真实仓验证（200 commits） |
