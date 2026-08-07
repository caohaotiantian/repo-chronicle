# chronicle.bundle.json

**文件名：** `chronicle.bundle.json`  
**schema `version`：** 1（与 animation_version / cli_json_version 独立）

```json
{
  "version": 1,
  "meta": {
    "head": "sha",
    "generated_at": "ISO-8601",
    "config_hash": "hex",
    "analysis_version": 1,
    "locale": "zh-CN"
  },
  "facts": {
    "metrics": {},
    "epochs": [],
    "events": [],
    "decisions": [],
    "graph": {
      "nodes": [
        { "id": "…", "type": "epoch|event|decision|path|commit|pr|issue", "label": "…" }
      ],
      "edges": [
        { "source": "…", "target": "…", "rel": "…" }
      ]
    }
  },
  "narrative": {
    "provider": "openai_compatible|ollama|none",
    "template_version": "1.0",
    "blocks": [
      {
        "slot": "repo_abstract|epoch_summary|event_story|decision_rationale|closing",
        "ref_id": "…",
        "text": "…",
        "inputs_hash": "…",
        "model": "…",
        "generated_at": "ISO"
      }
    ]
  },
  "animation": {
    "manifest": "animation/manifest.json",
    "frames": "animation/frames.ndjson"
  }
}
```

**硬规则：** UI 必须区分渲染 `facts` 与 `narrative`；不得把 narrative 写入 facts 存储。
