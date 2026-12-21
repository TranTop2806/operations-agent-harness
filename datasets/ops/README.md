---
license: cc0-1.0
language:
- en
tags:
- synthetic
- operations
configs:
- config_name: default
  data_files:
  - split: train
    path: fixtures.jsonl
---

# Operations assistant mock dataset

Six fictional records serve as fixtures for a local operations assistant. The dataset contains no production data or personal information.

| Column | Description |
| --- | --- |
| `kind` | Either `document` or `service` |
| `name` | Runbook title or service identifier |
| `value` | Runbook summary or current mock service status |

The split name groups all fixtures into one table. The harness reads them directly for mock search and service lookups. Incident receipts are generated at runtime. The fixtures cover healthy, degraded and down states. Unknown service names resolve to `unknown`.
