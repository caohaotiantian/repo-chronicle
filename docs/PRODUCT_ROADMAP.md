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

| 阶段 | 名称 | 状态 | 实际完成 | 验收 |
|------|------|------|----------|------|
| P0 | 地基：模型 + Git + Store + CLI | `done` | 2026-08-07 | pytest p0 |
| P1 | 平台：GitHub + GitCode Canonical | `done` | 2026-08-07 | pytest p1 |
| P2 | 分析：Epoch/Event/Decision/Lore 读 | `done` | 2026-08-07 | pytest p2 |
| P3 | 叙事：模板槽位 + 默认 LLM | `done` | 2026-08-07 | pytest p3 |
| P4 | 导出：报告数据 bundle + 动画帧 | `done` | 2026-08-07 | pytest p4 |
| P5 | 交互报告 UI | `done` | 2026-08-07 | report build |
| P6 | Gource 级 GSAP 动画 | `done` | 2026-08-07 | report test |
| P7 | Skill + Lore 写 + 集成文档 | `done` | 2026-08-07 | skill + e2e |
| P8 | 硬化与发布准备 | `done` | 2026-08-07 | `bash scripts/gates.sh` |

---

## P8 — 硬化与发布

| ID | 任务 | 状态 |
|----|------|------|
| P8-1 | 大仓策略与基准 | `done` | `git/scale.py` + `scripts/bench_index.py` |
| P8-2 | 用户文档完善 | `done` | `docs/USER_GUIDE.md` |
| P8-3 | 依赖许可检查 | `done` | `scripts/check_licenses.py` |
| P8-4 | 版本与变更日志 | `done` | `CHANGELOG.md` 0.1.0 |
| P8-5 | 样例报告说明 | `done` | `docs/SAMPLE_REPORT.md` |
| P8-6 | 全量 gates | `done` | `scripts/gates.sh` |
| P8-7 | e2e 全流程 | `done` | `tests/e2e` |

**Accept**：`bash scripts/gates.sh` 退出 0。

---

## 变更日志（路线图本身）

| 日期 | 变更 |
|------|------|
| 2026-08-07 | 初版：对齐 D1–D6，九阶段产品路线 |
| 2026-08-07 | 计划双评审 → 补全 docs/contracts/*；P0–P7 实现 |
| 2026-08-07 | P8 硬化完成；全量 gates；jiuwenswarm 验证 |
