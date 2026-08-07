# 真实项目验证报告

| 字段 | 值 |
|------|-----|
| 日期 | 2026-08-07 |
| 工具版本 | repo-chronicle 0.1.0 (`71c1f9e` 起 + 本轮修复) |
| 环境 | 无 `GITHUB_TOKEN` / `GITCODE_TOKEN` / LLM Key（公开 GitHub API） |

---

## 1. 验证矩阵

| 仓库 | 来源 | 结果 |
|------|------|------|
| jiuwenswarm | https://github.com/openJiuwen-ai/jiuwenswarm （depth 200） | **通过** |
| jiuwenswarm | https://atomgit.com/openJiuwen/jiuwenswarm （depth 100） | **Git 索引通过**（平台 API 无 Token 跳过） |

---

## 2. GitHub jiuwenswarm（主验证）

### 2.1 命令

```bash
git clone --depth 200 https://github.com/openJiuwen-ai/jiuwenswarm.git /tmp/jiuwenswarm-github
uv run repo-chronicle init --path /tmp/jiuwenswarm-github --json
uv run repo-chronicle query overview --path /tmp/jiuwenswarm-github --json
uv run repo-chronicle query timeline --path /tmp/jiuwenswarm-github --json --limit 5
uv run repo-chronicle query why --path /tmp/jiuwenswarm-github --q evolution --json
uv run repo-chronicle query history --path /tmp/jiuwenswarm-github --file jiuwenswarm/common/config.py --json
uv run repo-chronicle query search --path /tmp/jiuwenswarm-github --q symphony --json
uv run repo-chronicle export --path /tmp/jiuwenswarm-github --out /tmp/validation-jiuwenswarm --json
```

### 2.2 指标（修复公开 API 同步后）

| 指标 | 值 |
|------|-----|
| commits_indexed | 200 |
| authors | 52 |
| files_touched | 2919 |
| date_range | 2026-07-28 → 2026-08-07 |
| epochs | 1（窗口 < 45 天活动间隙阈值，符合启发式） |
| events | 59 |
| decisions | 155+ |
| narrative blocks | 28（规则降级，无 LLM Key） |
| **prs_indexed** | **50**（公开 API，无 Token，`max_items=50`） |
| github.synced | true |
| init 耗时 | ~0.8–4.5s（含 PR 同步时偏高） |
| export UI | index.html + assets 已附加 |
| decisions_without_evidence | **0** |
| 路径 C-quote 污染 | **0**（`core.quotepath=false`） |
| animation keyframes | 200 |
| graph | ~1000+ nodes / 1400+ edges |

### 2.3 查询抽检

| 查询 | 结果 |
|------|------|
| `timeline --limit 5` | 返回 feat/fix/里程碑类事件，含中文标题 |
| `why --q evolution` | fuzzy commit_msg 决策 + evidence |
| `history --file jiuwenswarm/common/config.py` | 多版本 M/A 轨迹 |
| `search --q symphony` | 命中 symphony 迁移相关 commit/decision |
| `why --q pull` | 含 **source_type=pr** 决策（公开 PR body 挖掘） |

### 2.4 报告产物

`/tmp/validation-jiuwenswarm/`：

- `chronicle.bundle.json`
- `animation/manifest.json` + `frames.ndjson`
- `index.html` + `assets/`（需先 `report` build）

本地预览：

```bash
python -m http.server 8787 --directory /tmp/validation-jiuwenswarm
# 打开 http://127.0.0.1:8787/
```

---

## 3. AtomGit jiuwenswarm

```bash
git clone --depth 100 https://atomgit.com/openJiuwen/jiuwenswarm.git /tmp/jiuwenswarm-atomgit
uv run repo-chronicle init --path /tmp/jiuwenswarm-atomgit --json
```

| 指标 | 值 |
|------|-----|
| commits_indexed | 100 |
| head | 与 GitHub 浅克隆 tip 可能不同（镜像/深度） |
| platform | remote 识别为 gitcode 族（`atomgit.com`） |
| PR/Issue | 无 `GITCODE_TOKEN` → 跳过（预期） |
| init 耗时 | ~0.8s |

---

## 4. 验证中发现并已修复的问题

| 问题 | 影响 | 修复 |
|------|------|------|
| `query search --text` 与 `--json/--text` **标志冲突** | 搜索命令完全不可用 | 改为 `--q` / `--query`；人读模式 `--plain` |
| 无 Token 时 GitHub **直接跳过** | 公开仓也无法同步 PR | 允许公开 API；默认不拉 review 明细（控频） |
| Issues API 前 N 条多为 PR | `issues_indexed=0` | 过滤 `pull_request` 后凑满 `max_items` |
| `atomgit.com` 未识别 | 平台探测失败 | host map 归入 gitcode 族 |

---

## 5. 已知限制（非阻塞）

1. **无 Token 公开 API 限流**（约 60 req/h）：默认 `max_items=50`，不拉 PR reviews/commits 列表。  
2. **浅克隆**：history 不完整；全历史需 `--depth` 加大或全量 clone。  
3. **单 epoch**：10 天密集提交不足以触发 45 天间隙切分。  
4. **LLM 叙事**：无 Key 时规则模板可用；有 `OPENAI_API_KEY` 可提升可读性。  
5. **AtomGit/GitCode API**：需 Token；本次未做鉴权联调。  

---

## 6. 验收结论

- **Git 编年史主路径**（索引 / 分析 / 查询 / 导出 / UI 包）在真实中型活跃仓上 **可用**。  
- **公开 GitHub PR 同步**在无个人 Token 情况下 **可用**（受配额限制）。  
- **Agent 四查询 + search** 经冲突修复后可用。  
- 建议生产使用：`GITHUB_TOKEN` + 可选 LLM Key + 全量 clone。

---

## 7. 复现清单

```bash
cd /path/to/repo_spring_and_autumn_annals
uv sync
cd report && npm test && npm run build && cd ..
bash scripts/gates.sh
# 真实仓
uv run python scripts/bench_index.py /tmp/jiuwenswarm-github --clean --json
```
