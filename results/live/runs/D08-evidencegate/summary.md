# EvidenceGate: MANUAL_REVIEW

Run: `D08-evidencegate`
Base: `b0a931b9a82f7d13129187a82029ea7c9a34cbac`
Head: `9f0d2b21c1bb4ab278caf92de76c95427fed5024`
Policy: `c-checkout-1.0`

| Rule | State | Reason |
|---|---|---|
| G001_HEAD | PASS | 工作区必须干净且 HEAD 等于待审提交 |
| G002_BINDING | PASS | 测试证据必须匹配 run、base、head 和当前策略 |
| G003_WORKTREE | PASS | 测试前后必须是同一干净提交 |
| G004_DIFF | PASS | 证据中的变更范围必须与真实 diff 一致 |
| G005_REQUIRED | PASS | 必须执行策略指定的全部测试命令，且 ID 不重复 |
| G006_EXIT:unit | PASS | 命令必须正常完成且无采集错误 |
| G007_ARTIFACT:unit | PASS | JUnit 实际用例必须匹配采集记录，日志和报告哈希有效 |
| G008_COMMAND:unit | PASS | 实际命令必须匹配可信策略 |
| G009_CASES:unit | PASS | 必需用例必须通过；跳过不计为通过，零用例不能通过 |
| G010_REVIEW | PASS | 审查必须完成并绑定当前 run 和提交 |
| G012_RISK | MANUAL_REVIEW | 高风险路径: migrations/README.md |
