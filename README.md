# repo-chronicle

**代码演进编年史** — 从本地 Git 提交与文件变更（默认可选同步 GitHub / GitCode 的 PR·Issue）构建可查询、可溯源的项目编年史；默认用 LLM 按固定模板槽位生成叙事，并与确定性 **facts** 严格分离；交付可交互报告（时间线、列表、图谱、溯源、详情浮窗、Gource 级 GSAP 动画）；通过 **Agent Skill + CLI 工具** 供其他 Agent 调用。

许可证：**Apache License 2.0**

## 状态

产品按阶段实现中。需求与设计见 [`docs/REQUIREMENTS_AND_DESIGN.md`](docs/REQUIREMENTS_AND_DESIGN.md)，进度见 [`docs/PRODUCT_ROADMAP.md`](docs/PRODUCT_ROADMAP.md)，稳定契约见 [`docs/contracts/`](docs/contracts/)。

## 快速开始（P0+）

```bash
uv sync
uv run repo-chronicle init --path /path/to/repo
uv run repo-chronicle query overview --json
```

## Agent 集成

安装 Skill 目录 `skills/repo-chronicle/`（P7 交付）。任意宿主只需能调用：

```bash
repo-chronicle query overview --json
repo-chronicle query why --path src/foo --json
repo-chronicle query timeline --json
repo-chronicle query history --path src/foo --json
```

详见 Skill 内 `references/INTEGRATION.md`（交付后）。

## 开发

```bash
uv sync --dev
uv run pytest -q
```
