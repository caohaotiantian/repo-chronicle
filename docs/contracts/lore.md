# Lore trailer 词汇表（v1）

参考 Lore Protocol 思想（Decision Shadow），本产品 **识别 + 辅助写入**，不强制团队使用。

## 支持的 trailer 键

| Key | 多值 | 含义 |
|-----|------|------|
| `Constraint` | 是 | 约束条件 |
| `Rejected` | 是 | 被拒方案；建议 `方案 \| 原因` |
| `Directive` | 是 | 给后续维护者/Agent 的指令 |
| `Confidence` | 否 | `low\|medium\|high` |
| `Scope-risk` | 否 | `narrow\|wide` |
| `Reversibility` | 否 | `clean\|messy\|irreversible` |
| `Tested` | 是 | 已测场景 |
| `Not-tested` | 是 | 未测场景 |
| `Why` | 是 | 简短原因（兼容 informal） |
| `Decision` | 否 | 一句话决策 |

Git 标准 trailer 解析：`Key: value` 位于 message 尾部空行后。

## 示例

```
feat(auth): refresh tokens inline on 4xx

Auth service returns inconsistent status on expiry.

Constraint: No token introspection API
Constraint: Must not add latency on non-expired path
Rejected: Extend TTL to 24h | security policy
Rejected: Background timer refresh | race condition
Confidence: high
Directive: Keep 4xx broad — do not narrow without upstream check
Tested: single expired refresh unit test
```

## `commit --assist`

- 默认 **dry-run**，打印 JSON message。  
- `--write` 才 `git commit`。  
- 从 staged diff + 可选用户要点生成 summary/body/trailers；trailers **仅使用上表键**。
