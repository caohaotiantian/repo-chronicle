# 平台 Provider 契约（GitHub + GitCode）

## 通用行为

| 项 | 规则 |
|----|------|
| 默认 | `platforms.enabled=true`；各 provider 默认 enabled |
| 无 token | **不失败**：跳过该平台，warning 写入 init/update JSON `warnings[]` |
| `--require-platforms` | 需要同步却失败则非 0 退出 |
| CI | 一律 mock/httpx 录制；禁止依赖外网 |
| 去重 ID | `{platform}:{number}` 或平台稳定 node id |

## Remote 探测

解析 `git remote get-url origin`（及全部 remote）：

| Host 子串 | platform |
|-----------|----------|
| `github.com` | github |
| `gitcode.com` | gitcode |
| `gitcode.net` | gitcode |
| `atomgit.com` | gitcode（族；API 仍走 GitCodeProvider 配置） |

可配置覆盖：`[platforms.github].owner/name`。

## Canonical ID

- Issue: `github:42` / `gitcode:42`
- PR: 同上命名空间内用 `pr` 前缀避免冲突：`github:pr:17`
- Review: `github:pr:17:review:99`

## GitHub（REST API v3）

| 项 | 值 |
|----|-----|
| Base | `https://api.github.com` |
| Auth | `Authorization: Bearer $GITHUB_TOKEN`（或 `GH_TOKEN`）；**公开仓可无 Token** |
| Accept | `application/vnd.github+json` |
| List PRs | `GET /repos/{owner}/{repo}/pulls?state=all&per_page=100&page=` |
| PR detail | `GET /repos/{owner}/{repo}/pulls/{n}` |
| PR commits | `GET /repos/{owner}/{repo}/pulls/{n}/commits`（默认仅 token 模式） |
| PR reviews | `GET /repos/{owner}/{repo}/pulls/{n}/reviews`（默认仅 token 模式） |
| Issues | `GET /repos/{owner}/{repo}/issues?state=all`（过滤 `pull_request` 字段存在的项） |
| 分页 | Link header `rel=next`；默认 `max_items=50` |
| 限流 | 遵循 `X-RateLimit-*`；无 Token 时遇 403 停止分页 |

映射：title/body/state/user.login/base.ref/head.ref/merged_at/html_url → Canonical。

## GitCode

GitCode 提供 GitHub 兼容风格 REST（以官方文档为准；实现时用 adapter 隔离差异）。

| 项 | 约定（v1 假设，实现时以探测/文档校正） |
|----|------------------------------------------|
| Base | `https://api.gitcode.com/api/v5` 或文档当前基址（代码常量 + 可配置 `base_url`） |
| Auth | `PRIVATE-TOKEN` 或 `Authorization: Bearer $GITCODE_TOKEN`（实现支持配置 `auth_header`） |
| 资源 | 对齐：项目 PR 列表、PR 详情、评论/评审、Issue 列表 |
| 分页 | `page` + `per_page` 查询参数 |

**实现要求：** `GitCodeProvider` 内集中映射函数；P1 契约测试用固定 JSON fixture，不依赖真实 API 形状猜错导致核心崩溃。

若公开 API 与假设不符：更新本文件 + fixture，不改 Canonical 模型。

## 增量

`index_meta` 键：`platform:github:last_sync_at`、`platform:gitcode:last_sync_at`。  
`update` 使用 `since` 过滤（若 API 支持）；否则全量拉后按 number/updated_at 去重合并。
