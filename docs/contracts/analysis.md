# 分析启发式契约（v1）

目标：**facts 可复现**——相同 commits + 配置 → 相同 epoch/event/decision IDs（算法版本写入 `index_meta.analysis_version=1`）。

## Epoch 分割（v1）

按时间排序 commits（默认全历史，非 first-parent 除非配置）。

1. **Tag 锚点（优先）**：annotated/lightweight tags 匹配 `v?MAJOR.MINOR` 或配置正则 → 强制 epoch 边界。  
2. **活动间隙**：相邻 commit 时间差 ≥ `epoch_gap_days`（默认 **45**）→ 新 epoch。  
3. **合并过碎 epoch**：commit 数 &lt; 3 的 epoch 并入相邻（优先并入后一段）。  
4. **ID**：`epoch-{rank}` rank 从 0 起按时间。  
5. **Title（facts）**：默认 `null`；展示名由 narrative `epoch_summary` 槽位生成，**不写回** epoch.title 除非用户手动/ADR。

## Event 检测（v1）

候选 commit 满足任一：

| 规则 | 条件 |
|------|------|
| E1 | 关联 tag（release） |
| E2 | message 含 `BREAKING CHANGE` 或 `!:` conventional |
| E3 | 单 commit 触达文件数 ≥ `min_event_files`（默认 **8**） |
| E4 | 顶层目录新增/删除（path 第一段集合变化） |
| E5 | merge commit 且触达文件 ≥ 5 |
| E6 | 链接到已索引 PR（有 pr_commit_links） |

**聚类**：同一日历日且共享 ≥50% paths 的候选合并为一个 Event。  
**ID**：`evt-{shortsha}`（primary_sha 前 8 位）；聚类用最早 sha。  
**importance**：归一化 0–1：文件数、是否 release、是否 BREAKING 加权。

## Decision 挖掘（v1，默认无 LLM 决策推断）

**明确 non-goal（v1）：** 不用 LLM 生成 Decision 事实行；LLM 仅用于 narrative 槽位（P3）。`source_type=llm` 预留，v1 不写入。

| 优先级 | source_type | status | 规则 |
|--------|-------------|--------|------|
| 1 | adr | verified | 扫描 `docs/adr/**`、`adr/**`、`ADR-*.md`；解析 Title/Context/Decision/Consequences |
| 2 | trailer | verified | Lore keys 见 lore.md；每个逻辑决策可多 trailer |
| 3 | inline | fuzzy | 行匹配 `(?i)#\s*(DECISION|WHY|TRADEOFF)\s*:` |
| 4 | pr | fuzzy | PR body 含 `Decision:` / `ADR` / `why we` 等启发式段落；evidence=PR |
| 5 | commit_msg | fuzzy | body 多段且 summary 匹配 `^(feat|fix|refactor) capt` 且 body 长度 > 80 |

**confidence：** verified=0.9，fuzzy=0.55，imported=0.8。  
**ID：** `dec-{source}-{hash8}` hash 来自 title+primary ref。

## Evidence

每条 decision ≥1 evidence。无 evidence 不得入库。

## Graph edges（报告溯源）

| rel | 含义 |
|-----|------|
| `evidence_of` | evidence → decision |
| `governs` | decision → path |
| `linked_pr` | event/decision → pr |
| `in_epoch` | event → epoch |
| `co_change` | path → path（可选，Should） |
