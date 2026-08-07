# 样例报告说明（jiuwenswarm）

## 如何生成

```bash
git clone --depth 200 https://github.com/openJiuwen-ai/jiuwenswarm.git /tmp/jiuwenswarm-github
cd /path/to/repo_spring_and_autumn_annals
uv sync
cd report && pnpm install && pnpm build && cd ..
uv run repo-chronicle init --path /tmp/jiuwenswarm-github --json
uv run repo-chronicle export --path /tmp/jiuwenswarm-github --out /tmp/jiuwenswarm-report --json
uv run python -m http.server 8787 --directory /tmp/jiuwenswarm-report
# 或: uv run repo-chronicle serve --path /tmp/jiuwenswarm-github --port 8787
```

## 预期产物

| 文件 | 说明 |
|------|------|
| `chronicle.bundle.json` | facts + narrative + 动画引用 |
| `animation/manifest.json` | 时长、作者色、事件标记 |
| `animation/frames.ndjson` | 按 commit 的 path ops |
| `index.html` + `assets/` | 交互 UI（export 时若已 build report） |

## 实测快照（2026-08-07，depth=200）

| 指标 | 约值 |
|------|------|
| commits | 200 |
| authors | 52 |
| files touched | ~2900 |
| events | ~59 |
| decisions | ~155 |
| narrative blocks | ~28（无 LLM Key 时为规则模板） |
| init 耗时 | ~0.7s（本机，git-only） |

## UI 验收清单

1. 左侧时间线显示 epoch 与事件列表  
2. 右侧决策列表带 status 徽章（verified/fuzzy）  
3. 中间动画：Play 后文件节点生长；Scrub 可拖动  
4. 点击事件：底部详情浮层 + 动画 seek + 图谱高亮  
5. facts（蓝）与 narrative（紫）分区清晰  
6. 证据区展示 commit/ADR 引用，无「无证据决策」  

## 录屏建议（可选）

1. 打开 overview 数字  
2. Play 动画 5–10 秒  
3. 点开一个 `feat`/`fix` 事件看路径  
4. 搜索/打开一条 `fuzzy` 决策展示 evidence  
