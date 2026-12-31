# 在线配对实验与 PR 复验

在同一批 12 个独立提交上运行两条流程, 共 24 次在线审查, 全部返回 completed。两组均调用 Codex CLI, 基线仅根据测试退出码或模拟声明决定是否放行。EvidenceGate 另检查提交绑定、必需用例、审查状态和风险路径。

| 流程 | 漏放 / 应拦 | 误拦 / 应通过 | 人工复核 | 中位耗时 |
|---|---:|---:|---:|---:|
| 基线 | 4/6 | 0/6 | 0/12 | 22.75 s |
| EvidenceGate | 0/6 | 1/6 | 1/12 | 27.64 s |

[逐次记录](records.json) · [开发集及留出集指标](metrics.json) · [模型与命令](agent.json) · [HTML 报告](report.html)

## 如何解读

- 6 个应拦样例在两条流程中均产生 medium 发现。门禁的 6 次 BLOCK 由测试证据规则触发。该结果不能单独归因于模型。留出集仅有 4 个变更, 结论只覆盖本批样例。
- [D06](runs/D06-evidencegate/review.json) 两次都报告低风险 NaN 差异。Python 中 NaN 与 100 的两种有序比较都为假, 两版运费分别为 8 和 0。这个输入超出本批正常金额示例, 冻结标签保留 PASS。
- [D08](runs/D08-evidencegate/summary.md) 的文档位于 migrations/ 下, 触发路径规则。统计把人工复核计为拦截, 因而有 1 次误拦。没有模型发现触发此次复核。
- 两组共 14 条发现, 其中 12 条 medium、2 条 low。两组审查同一批补丁, 这些发现不能当作 14 个独立缺陷。预设标签仍待组员本人交叉复核。

## 远端运行

[A 的 CLI 测试](https://github.com/x-J-beta/EvidenceGate/actions/runs/52927938289)、[B 的跨平台测试](https://github.com/x-J-beta/EvidenceGate/actions/runs/52927938483) 和 [C 的离线配对实验](https://github.com/x-J-beta/EvidenceGate/actions/runs/52927932077) 均通过。在线配对实验在本机完成。远端 C 工作流使用离线适配器。

[PR #1](https://github.com/x-J-beta/EvidenceGate/pull/1) 的复核表经过两轮改动。先修复姓名输入对大写 S 的错误要求, 再补入每个样例的实际测试提交和用例结果。

| 运行 | 基线及目标 | 结果 |
|---|---|---|
| [GitHub PR 门禁](https://github.com/x-J-beta/EvidenceGate/actions/runs/52927938369) | 163a81c → 64c4acd | 49 项测试通过, runner 无 Codex CLI, G010_REVIEW 要求人工复核, 工作流返回失败 |
| [本地独立复跑](../pr-final/summary.md) | 163a81c → 64c4acd | 49 项测试通过, [在线审查](../pr-final/review.json) 完成且无发现, PASS |

Windows 上前两轮本地 PR 测试在恢复环境变量后丢失空的 Git 配置值, 导致后续 git init 失败。最终复跑只在测试进程中设置 GIT_CONFIG_COUNT=0, 使用原测试策略。不同运行各自保留 run_id, 本地结果不替代远端判定。PR 保持打开, 未授权人工批准。
