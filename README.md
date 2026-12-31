# EvidenceGate

[![Gate tests](https://github.com/x-J-beta/EvidenceGate/actions/workflows/b-selftest.yml/badge.svg)](https://github.com/x-J-beta/EvidenceGate/actions/workflows/b-selftest.yml)
[![Paired experiment](https://github.com/x-J-beta/EvidenceGate/actions/workflows/c-paired-experiment.yml/badge.svg)](https://github.com/x-J-beta/EvidenceGate/actions/workflows/c-paired-experiment.yml)

EvidenceGate 把代码审查意见和测试执行记录关联到同一次运行、同一个提交。门禁检查必需用例是否实际通过, 并保留 PASS、BLOCK 或 MANUAL_REVIEW 的理由。

| 模块 | 主要输入 | 输出 |
| --- | --- | --- |
| [A 审查](review/README.md) | context.json 和 diff.patch | review.json |
| [B 采集与判定](docs/CONTRACT.md) | 可信测试策略、目标仓库、审查意见 | test_run.json 和 decision.json |
| [C 配对实验](experiments/run.py) | 12 个 checkout 变更, 每个运行两条流程 | records.json、metrics.json 和 report.html |

## 本地复现

使用 Python 3.12、Git 和独立虚拟环境。从仓库根目录执行以下命令, 每次选择一个新的输出目录。

```sh
python -m pip install -r requirements-c.txt
python -m unittest discover -s review/tests -v
python -m unittest discover -s tests -v
python -m unittest reports.test_metrics -v
python -m experiments.run --output rerun
python -m reports.build --input rerun
```

打开 rerun/report.html。实验以金额 100 为免运费边界, 检查旧提交测试、缺失证据、跳过或删除必需测试等场景。统计将人工复核计为暂停放行。默认适配器使用固定规则, 不用于评估在线模型。

## 运行边界

配对实验使用 samples/policy.json 和 samples/target.bundle。PR 工作流从基线读取审查代码和 policies/default.json, 在目标提交执行测试。公共 runner 没有配置模型凭据, 审查未完成时需人工复核。不要把密钥传给 PR 代码。

实验的原始运行日志含本机路径, 本仓库提供复现代码和样例。组员复核记录由复核者本人填写。

## 独立复核

下载 [复核表](samples/independent-review.html) 后在浏览器中打开。A、B 分别阅读 12 个补丁, 独立填写判断和理由, 导出 peer-A.json 或 peer-B.json。表单不显示预设标签, 也不上传填写内容。请将结果交给组内负责人汇总, 避免将个人信息提交到公开仓库。
