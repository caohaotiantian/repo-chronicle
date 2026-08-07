# repo-chronicle

**代码演进编年史** — 从本地 Git 提交与文件变更（默认可选同步 GitHub / GitCode 的 PR·Issue）构建可查询、可溯源的项目编年史；默认用 LLM 按固定模板槽位生成叙事，并与确定性 **facts** 严格分离；交付可交互报告（时间线、列表、图谱、溯源、详情浮窗、Gource 级 GSAP 动画）；通过 **Agent Skill + CLI 工具** 供其他 Agent 调用。

许可证：**Apache License 2.0**

## 状态

产品按阶段实现中。需求与设计见 [`docs/REQUIREMENTS_AND_DESIGN.md`](docs/REQUIREMENTS_AND_DESIGN.md)，进度见 [`docs/PRODUCT_ROADMAP.md`](docs/PRODUCT_ROADMAP.md)，稳定契约见 [`docs/contracts/`](docs/contracts/)。

## 快速开始

```bash
uv sync
uv run repo-chronicle init --path /path/to/repo
uv run repo-chronicle query overview --json
uv run repo-chronicle query why --file src/foo --json
uv run repo-chronicle query timeline --json

# 交互报告（需先 build 前端一次）
cd report && pnpm install && pnpm build && cd ..
uv run repo-chronicle export --path /path/to/repo --out ./report-data
uv run repo-chronicle serve --path /path/to/repo --port 8787
```

环境变量（可选）：

- `GITHUB_TOKEN` / `GH_TOKEN`、`GITCODE_TOKEN` — PR/Issue 同步  
- `REPO_CHRONICLE_LLM_API_KEY` 或 `OPENAI_API_KEY` — 默认叙事 LLM（无 Key 时规则降级）

## Agent Skill

安装 `skills/repo-chronicle/`。CLI 契约见 `docs/contracts/cli-json.md` 与 Skill 内 `references/INTEGRATION.md`。

```bash
repo-chronicle query overview --json
repo-chronicle query why --file src/foo --json
repo-chronicle query timeline --json
repo-chronicle query history --file src/foo --json
repo-chronicle commit --assist --constraint "…" --rejected "…|reason"  # 默认 dry-run
```

## 真实仓验证样例

- GitHub: https://github.com/openJiuwen-ai/jiuwenswarm  
- AtomGit: https://atomgit.com/openJiuwen/jiuwenswarm  

浅克隆约 200 commits 时，本机 `init` 约 0.7s 量级；export 生成 `chronicle.bundle.json` + 动画帧 + UI。

## 文档

| 文档 | 内容 |
|------|------|
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | 安装、配置、查询、报告 |
| [docs/SAMPLE_REPORT.md](docs/SAMPLE_REPORT.md) | jiuwenswarm 样例验收 |
| [docs/VALIDATION_REPORT.md](docs/VALIDATION_REPORT.md) | 真实仓验证报告 |
| [docs/contracts/](docs/contracts/) | CLI/Schema/平台/动画契约 |
| [CHANGELOG.md](CHANGELOG.md) | 版本变更 |
| [docs/PRODUCT_ROADMAP.md](docs/PRODUCT_ROADMAP.md) | 阶段进度 |

## 开发与门禁

```bash
uv sync
bash scripts/gates.sh
# 或分步：
uv run pytest -q
uv run python scripts/validate_skill.py
uv run python scripts/check_licenses.py
cd report && pnpm test && pnpm build
uv run python scripts/bench_index.py /path/to/repo --clean --json
```
