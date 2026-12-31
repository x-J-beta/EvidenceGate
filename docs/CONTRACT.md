# A / B / C 接口 v1.0

## 文件与字段

所有运行对象都必须有 `schema_version="1.0"`、非空 `run_id`、完整小写 `base_sha` 和 `head_sha`（40 或 64 字符）。额外未知字段、类型错误、重复 JSON key 均拒绝。策略属于独立版本化配置，不带 run 标识。规范定义在 `gate/contracts.py`，`python -m tools.export_schemas` 导出 `schemas/*.schema.json`。

`context.json`：上述四字段加 `repo_path`。相对路径以 context 文件目录为起点。base/head 必须是实际存在的 Git commit。diff 由 base 到 head 的双点比较生成；C 必须记录这一口径。

`review.json` 示例（SHA 为接口展示占位，实际必须复制 context）：

```json
{
  "schema_version": "1.0",
  "run_id": "run-001",
  "base_sha": "1111111111111111111111111111111111111111",
  "head_sha": "2222222222222222222222222222222222222222",
  "status": "completed",
  "rule_version": "a-review-1.0",
  "requires_human_review": false,
  "findings": []
}
```

发现的字段：`id`、`file`、`line`（正整数）、`type`、`severity`（low/medium/high/critical）、`evidence`、`suggested_validation`。high/critical 或 requires_human_review=true 触发人审；LLM 发现本身不成为确定性 BLOCK。A 调用失败写 status=failed/incomplete，不能伪装成空 findings 的 completed。

`test_run.json`：公共头、collector_version、policy_digest、起止时间、前后 Git 状态、changed_paths、deleted_paths、commands、errors。每条 command 保存 id、实际 argv、status、退出码、耗时、日志/JUnit 引用及 SHA-256、实际用例列表。用例 ID 为 `classname::name`（无 classname 时只有 name）。skipped 不计为 passed。策略中的 min_passed 与 required_case_ids 均基于这些实际元素判断，不信任 testsuite 的 tests/failures 统计属性。

`decision.json`：公共头、策略版本/摘要、最终状态、退出码、耗时、checks、artifacts、ci。每项检查包含稳定 code、状态、可读原因与证据路径。check 不输出 C 的 expected 标签。C 可把 `checks[].code` 聚合为失败原因类别。

`artifacts` 是“相对于运行目录的文件路径 → 原始文件 SHA-256”的映射；C 按此映射读取、核对文件，不固定猜测批准文件名。复制整个运行目录可离线阅读已有结果和证据；这不等于在另一机器执行过测试，也不需要为阅读结果重新运行 check。新环境中的重新判定或复现实验仍须准备对应仓库、策略和依赖并重新采集。

| 耗时字段 | 含义 | C 的使用方式 |
|---|---|---|
| `decision.duration_seconds` | 本次 `evaluate` 的门禁判定耗时 | 仅报告门禁开销 |
| `test_run.commands[].duration_seconds` | 每条测试命令的耗时 | 分析测试成本，不代表整个流程耗时 |
| `test_run.started_at` / `finished_at` | 本次测试采集的起止时间 | 描述采集阶段，含状态检查和证据处理 |
| 全流程耗时（由 C 记录） | 调度开始到流程结束的实际时间 | 用单调时钟计时，包含 A/B 执行与调度；人工等待时间另记 |

## 稳定规则码

| 规则 | 意义 | 失败处理 |
|---|---|---|
| G001_HEAD | 当前实际 HEAD 和工作区 | BLOCK |
| G002_BINDING | 测试证据的 run/base/head/policy | BLOCK |
| G003_WORKTREE | 测试前后提交相同且干净 | BLOCK |
| G004_DIFF | 变更范围与真实 Git diff 一致 | BLOCK |
| G005_REQUIRED | 必需命令完整且不重复 | BLOCK |
| G006_EXIT:test | 命令完成、返回 0、无采集错误 | BLOCK |
| G007_ARTIFACT:test | 原始日志/JUnit 存在、哈希有效、解析一致 | BLOCK |
| G008_COMMAND:test | argv 与可信策略一致 | BLOCK |
| G009_CASES:test | 必需用例通过、数量足够、无失败/错误 | BLOCK |
| G010_REVIEW | A 的审查完整且绑定当前运行 | MANUAL_REVIEW |
| G011_APPROVAL | 可选人工批准有效且未过期到另一提交/审查 | MANUAL_REVIEW |
| G012_RISK | 风险路径、策略变更、删除测试、Agent 风险 | MANUAL_REVIEW，可被有效批准解除 |

优先级 BLOCK > MANUAL_REVIEW > PASS。缺失配置是运行错误，退出码 3；C 应单独报告这类基础设施失败，不能当作成功样例，也不要无声丢弃分母。

## 测试策略

argv 是字符串数组，shell=False。支持 `{python}`（当前解释器）、`{junit}`（本次新建的报告绝对路径）、`{gate_root}`（可信 B 实现根目录）三个替换标记。每条命令必须包含 `{junit}`。cwd 始终为目标仓库。每条报告使用新 UUID，避免捡到历史文件。

可使用 pytest：`["{python}", "-m", "pytest", "tests", "--junitxml={junit}"]`，由目标项目环境安装并锁定 pytest。框架无关接入条件是生成 JUnit；当前不解析纯文本“passed”字样。指定的稳定用例 ID 是防止删测/跳测的主要确定性条件。测试文件被删除也会触发人工复核。

当前默认策略是接入模板：`min_passed=1`、`required_case_ids=[]`，不能据此声称已覆盖正式项目的必需测试。C 选定项目后提供测试命令、依赖和稳定用例 ID，B/维护者据此设置最少通过数、必需用例与风险/保护路径并冻结策略版本。当前不填入尚未确定的正式项目配置。

风险路径使用 Python fnmatchcase 对仓库相对 POSIX 路径匹配，`*` 可跨目录。修改策略后会改变 policy_digest，历史证据须重跑。命令参数和输出路径按本次机器解析，搬移运行目录后要重跑采集，不能把旧绝对 argv 当成另一环境已执行。

## 人工复核记录

复核者在受控位置产生 approval.json，CLI 通过显式 `--approval 路径` 接收，B 不自动相信运行目录中的批准文件。

字段：公共头 + reviewer、decision="approve"、reason、approved_at、policy_digest、review_digest。digest 使用 `gate.common.digest` 的规范 JSON SHA-256；reviewer 必须位于可信策略 authorized_reviewers 中。批准绑定 run/base/head/策略/审查，改动任一项失效。时间字段用于审计，不实现按时长自动过期。

B 只读取一次显式传入的批准文件，将同一份原始字节用于归档、哈希与解析，归档路径为 `approvals/<原始字节 SHA-256>.json`。`decision.artifacts` 和 `G011_APPROVAL.evidence` 引用该实际相对路径。源文件后续变化或删除不影响已归档快照；不同内容保存为不同文件，同内容只核对并复用，B 不覆盖已有归档。此文件哈希不同于上面规范 JSON 的 policy/review digest，不能混用。

读取成功但格式无效的输入也保存原始快照用于排查，此时 G011 为 MANUAL_REVIEW，C 应按原始文件读取，不假定它一定能解析为合法 approval。读取、写入失败或已有归档内容不匹配时，同样暂停放行，不把失败的归档标记为已验证证据。确定性测试失败仍优先判为 BLOCK。归档不提供文件系统级防篡改，C 应核对 decision 中的哈希。

之后再次调用 check 时仍需显式传入 `--approval` 才会验证批准；仅存在历史归档不会自动批准。JSON Schema 仍为 v1.0，A 的 review 格式与 C 的 decision 字段不变。

该文件接口不提供身份认证：姓名不是登录凭据。调用者必须保证文件来自真实授权人员，生产 CI 应由受保护 Environment/审核 API 导入。PR 工作流默认不接受 PR 作者提交的 approval，避免自批。Demo 的批准仅测试字段和绑定逻辑。

## 交给 A 和 C 的最短联调方式

A：读取 `schemas/review.schema.json`，对 demo 的 `pass/context.json` 生成符合 schema 的审查输出，替换模拟 review，再调用 check。A 只写 review 文件，不修改目标仓库与 B 测试记录。

C：先运行 demo，读取四个 decision，开发报告与指标。正式样例每次使用新 run_id 和独立干净工作区；不要传入标签。收集 collect/check 的非零退出码并保留原始证据。自动放行评估中 MANUAL_REVIEW 按拦截计算，另报人审比例和实际耗时。
