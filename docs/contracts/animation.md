# 动画数据契约（Gource 级回放）

## 设计目标（可操作定义）

**Must（相对 Gource 对齐）：**

1. 目录树 + 文件叶随时间出现/更新/消失  
2. 作者「活动点」移向变更文件  
3. 播放 / 暂停 / 变速 / 时间 scrub  
4. 可 seek 到 Event 时间戳并高亮关联 paths  
5. 样例 fixture 仓可流畅播放（目标 ≥30fps；路径过多时采样）

**Non-goals（v1）：** 真 3D、音频、ffmpeg 视频导出（Could）、像素级复刻 Gource 皮肤。

## 导出目录

```
report-data/   # export 输出
  chronicle.bundle.json
  animation/
    manifest.json
    frames.ndjson     # 每行一帧增量；禁止 frames.bin.json 混名
  graph.json          # 可选：与 bundle 内 graph 重复时以 bundle 为准
```

## `animation/manifest.json`

```json
{
  "animation_version": 1,
  "repo": "name",
  "t0": 0,
  "t1": 999999,
  "duration_ms": 120000,
  "max_paths": 2000,
  "keyframe_count": 100,
  "coords": "radial_v1",
  "events": [
    { "id": "evt-abc", "t": 12345, "label": "…", "path_prefix": "src/" }
  ],
  "authors": [
    { "id": "a1", "name": "Alice", "color": "#4e79a7" }
  ]
}
```

`t` 为相对秒或 commit 序号（manifest 内 `time_unit`: `unix` | `commit_index`）。v1 使用 **`commit_index`**（0..n-1）便于对齐 git。

## `frames.ndjson` 每行

增量帧（相对上一帧）：

```json
{
  "i": 0,
  "t": 0,
  "sha": "abc…",
  "ops": [
    { "op": "add", "path": "src/a.py", "author_id": "a1" },
    { "op": "mod", "path": "src/a.py", "author_id": "a1" },
    { "op": "del", "path": "old.txt", "author_id": "a1" },
    { "op": "ren", "path": "src/b.py", "old_path": "src/a.py", "author_id": "a1" }
  ]
}
```

布局坐标由前端按 `coords=radial_v1` 从 path 集合计算（确定性：path 排序哈希），**不强制**后端写 x,y（可选 `layout` 字段预计算大仓）。

## 性能

- `max_paths`：超出按 churn 保留热点路径，其余折叠到 `…/(other)`。  
- `sample_every_n_commits` / `max_keyframes` 限制帧数。  
- 前端 GSAP timeline 的 label = event id。
