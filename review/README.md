# EvidenceGate Agent 审查 (A)

在项目根目录运行。依赖 Python 3.10+ 和 `review/requirements.txt` 中的 jsonschema。

## 离线演示

```sh
python -m review --input review/examples/context.json --output review.json --agent python review/examples/mock_agent.py
python -m unittest discover -s review/tests -v
```

样例使用虚构提交号和固定响应。`review/examples/review.json` 是给 B 和 C 联调的示例。
补丁将免运费条件从 >= 100 改为 > 100, 导致金额恰好为 100 时结果错误。
模拟程序仅用于演示协议, 不用于正式实验。

## 实际调用

默认使用已登录的 Codex CLI。运行前确认可以将补丁内容发送给所选模型。

```sh
python -m review --input context.json --output review.json
```

每次运行使用独立目录。调用方按 `schemas/context.schema.json` 准备 context.json,
并将对应 base_sha 到 head_sha 的 UTF-8 unified diff 保存为同目录的 diff.patch。
模块只读取提供的补丁, 不检出仓库或核对补丁来源。repo_path 不传入提示词。
请勿在补丁或上下文中附加实验标签。

默认超时 120 秒, 可用 `--timeout 60` 调整。自定义 `--agent 可执行文件 参数...`
放在最后, 由可信调用方指定。程序通过标准输入接收 UTF-8 文本, 其中包含
[Review Skill](skills/evidencegate-review/SKILL.md)、响应 schema、运行标识和补丁。
标准输出只写一个 JSON 对象, 日志写标准错误。无发现时的响应示例如下。

```json
{"status":"completed","requires_human_review":false,"findings":[]}
```

适配器从上下文复制四个标识字段, 从 Skill 的 metadata.version 读取 rule_version。
发现字段遵循 [review v1](../schemas/review.schema.json), id 必须唯一, 文本不得为空白。
high 或 critical 发现强制建议人工复核。该模块不执行测试或决定 PR 是否放行。

| 退出码 | 含义 | 调用方处理 |
| --- | --- | --- |
| 0 | completed | 读取 findings 和 requires_human_review |
| 1 | incomplete 或 failed | 读取报告并转人工复核, 查看标准错误 |
| 2 | 参数、上下文或文件读写错误等 | 不使用输出路径中的任何旧文件 |

上下文有效时, 缺失或空补丁、调用超时、非零退出、响应格式错误均生成 failed 报告。
incomplete 可保留已确认的发现。格式校验无法证明审查意见正确或覆盖了全部变更。
