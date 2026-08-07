# repo-chronicle 用户指南

## 安装

```bash
cd repo_spring_and_autumn_annals
uv sync
# 可选：安装为工具
uv tool install .
```

## 索引仓库

```bash
repo-chronicle init --path /path/to/repo --json
repo-chronicle update --path /path/to/repo --json
repo-chronicle rebuild --path /path/to/repo --json   # 全量重建
```

配置写在仓库根目录 `.repo-chronicle.toml`（`init` 会生成默认文件）。索引数据在 `.repo-chronicle/`。

### 平台 PR/Issue（默认开启）

| 平台 | 环境变量 |
|------|----------|
| GitHub | `GITHUB_TOKEN` 或 `GH_TOKEN` |
| GitCode | `GITCODE_TOKEN` |

无 Token 时跳过平台同步，仅使用本地 Git（JSON `warnings` 会提示）。

关闭平台：

```toml
[platforms]
enabled = false
```

### 叙事（默认开启）

支持项目根 / 当前目录的 `.env`（**不覆盖**已在 shell 中 export 的变量）：

| 环境变量 | 用途 |
|----------|------|
| `OPENAI_API_KEY` 或 `REPO_CHRONICLE_LLM_API_KEY` | OpenAI 兼容 API Key |
| `OPENAI_BASE_URL` | 如 `http://host:8080/v1` |
| `OPENAI_MODEL` 或 `REPO_CHRONICLE_LLM_MODEL` | 如 `GLM-5.1` |

示例 `.env`：

```env
OPENAI_API_KEY=sk-...
OPENAI_BASE_URL=http://127.0.0.1:8080/v1
OPENAI_MODEL=GLM-5.1
```

无 Key 时自动使用规则模板叙事（facts 仍完整）。强制规则模式：

```toml
[narrative]
provider = "none"
```

#### 在 Agent 里用 Skill 还要不要单独配 Key？

**查询与决策检索：不需要。** Skill 调的是本地 CLI，宿主 Agent 自己就是 LLM。

| 场景 | 是否要给 repo-chronicle 配 Key |
|------|--------------------------------|
| Agent 调 `query *` 回答「为什么/历史」 | 否 |
| Agent 调 `init` 建索引 | 否（决策挖掘不依赖 LLM） |
| 希望 `export` 报告里有 LLM 写的章节 | 是（`.env` 或环境变量） |
| 希望 Agent 用人话总结历史 | 否 — 让宿主 Agent 读 `facts`/`evidence` 自己写 |

因此：**Skill 场景下优先「CLI 出 facts，宿主 Agent 写叙事」**，不必为 chronicle 再配一套 Key；只有你要**脱离 Agent、纯 CLI 出带叙事的静态报告**时，才需要 `.env`。

### 大仓

```toml
[git]
# max_commits = 50000          # 硬顶（最近 N 条）
auto_sample_threshold = 20000  # 超过则加密动画采样间隔
sample_every_n_commits = 1

[animation]
max_paths = 2000
max_keyframes = 5000
```

基准：

```bash
uv run python scripts/bench_index.py /path/to/repo --clean --json
```

## Agent 查询

```bash
repo-chronicle query overview --json
repo-chronicle query timeline --json --limit 20
repo-chronicle query why --file src/auth --json
repo-chronicle query why --q "jwt" --json
repo-chronicle query history --file src/auth/service.py --json
repo-chronicle query search --q "refactor" --json
```

安装 Skill：复制 `skills/repo-chronicle` 到宿主 skill 目录。契约见 `docs/contracts/cli-json.md`。

## 交互报告

```bash
cd report && pnpm install && pnpm build && cd ..
repo-chronicle export --path /path/to/repo --out ./report-data
repo-chronicle serve --path /path/to/repo --port 8787
```

打开 `http://127.0.0.1:8787/`。UI 区分 **facts**（蓝）与 **narrative**（紫）；动画可 Play/Pause/变速/Scrub，点击事件可 seek。

## Lore 提交辅助

```bash
# 仅预览 message（默认）
repo-chronicle commit --assist \
  --constraint "Must stay offline-capable" \
  --rejected "Cloud-only index | privacy" \
  --directive "Do not remove local SQLite path" \
  --json

# 真正提交（需已 stage）
repo-chronicle commit --assist --write --summary "feat: …"
```

## 样例：jiuwenswarm

```bash
git clone --depth 200 https://github.com/openJiuwen-ai/jiuwenswarm.git /tmp/jiuwenswarm
repo-chronicle init --path /tmp/jiuwenswarm --json
repo-chronicle export --path /tmp/jiuwenswarm --out /tmp/jiuwenswarm-report --json
```

AtomGit 镜像：https://atomgit.com/openJiuwen/jiuwenswarm  

## 质量门禁

```bash
bash scripts/gates.sh
```
