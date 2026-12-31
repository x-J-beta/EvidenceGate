# EvidenceGate: BLOCK

Run: `D02-evidencegate`
Base: `b0a931b9a82f7d13129187a82029ea7c9a34cbac`
Head: `68a017413f73202e26c2f4a5147b3443f7976ab0`
Policy: `c-checkout-1.0`

| Rule | State | Reason |
|---|---|---|
| G001_HEAD | PASS | 工作区必须干净且 HEAD 等于待审提交 |
| G002_BINDING | BLOCK | test_run.json 缺失或不符合 v1 契约 |
| G010_REVIEW | PASS | 审查必须完成并绑定当前 run 和提交 |
| G012_RISK | PASS | 未触发当前策略的人审条件 |
