# js-cli · James Shao’s CLI

[![Engineering skills CI](https://github.com/JJJJJamesShao/js-cli/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/JJJJJamesShao/js-cli/actions/workflows/checks.yml)

用中英文描述一个工程问题，附上手里的材料。`js-cli` 会选择并执行对应的 skill，在 JSON 结果里说明选择依据。9 个入口覆盖 Agent 构建、客户端开发和工程验收。运行时使用 Python 标准库，离线即可选技能。

## 试一次

```sh
git clone https://github.com/JJJJJamesShao/js-cli.git
cd js-cli
python3 -m engskills "把 PRD 和 HTML demo 拆成原生组件和验收矩阵" -i examples/handoff.json
```

要使用短命令，在仓库根目录执行以下命令。需要 Python 3.9 或以上版本。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
js-cli "按 token 预算编排任务" -i examples/orchestration.json
js-cli --workflow "从缺陷清单追查根因"
```

## 可复跑的验收示例

以库存预留为例，先生成写入验收计划，再运行合成回执的通过与阻断用例。从仓库根目录运行：

```sh
python3 -m engskills "回执丢失后重放会重复建单吗" -i examples/state.json
python3 -m unittest discover -s tests -p 'test_state.py' -v
```

- CLI 返回 `state-write-acceptance` 和 `planned`，同时给出 `plan_id` 与七项检查。此时已有可执行的验证计划。
- 测试提交绑定同一计划的完整回执，并断言验收为 `passed`。重启后重放同一请求若产生两个写入，或并发场景缺少实测回执，测试会断言验收为 `blocked`。
- 命令中的回执为合成数据，用于复跑验收检查器。实际交付由 runner 收集观察值，再按对应的 `plan_id` 回填核对。

主分支 CI 在 Python 3.9 和 3.13 上运行测试，并从仓库外冒烟验证安装后的各个技能入口。 [GitHub Actions 检查](https://github.com/JJJJJamesShao/js-cli/actions/workflows/checks.yml)

## 技能目录

| 什么时候用 | 自动选择的 skill | 可以交给它的材料 |
| --- | --- | --- |
| PRD 和 HTML demo 准备交给客户端开发，检查需求、原生组件、状态、动作与验收项能否对得上 | [prd-ui-handoff](engskills/skills/prd-ui-handoff/SKILL.md) | [交接矩阵](examples/handoff.json) |
| 从 iOS 移植到 Android，先跑通一条旅程，然后核对源端与目标端差异 | [ios-android-port](engskills/skills/ios-android-port/SKILL.md) | [移植契约](examples/port.json) |
| 用同次运行的有序检查点验证页面旅程和测试覆盖 | [page-journey-harness](engskills/skills/page-journey-harness/SKILL.md) | [旅程契约](examples/journey.json) |
| 按任务依赖、文件归属、并发容量和预算安排工作 | [cost-aware-orchestrator](engskills/skills/cost-aware-orchestrator/SKILL.md) | [任务及模型预算](examples/orchestration.json) |
| 从缺陷报告和复现追查根因，记录修复前后与回归观察 | [bug-triage-fix](engskills/skills/bug-triage-fix/SKILL.md) | [缺陷报告](examples/bug.json) |
| 将两份独立代码审查与发现裁定绑定到同一源码快照 | [cr](engskills/skills/cr/SKILL.md) | [变更范围](examples/review.json) |
| 检查拟定模块有没有归属冲突、依赖环，哪些可以并行开发 | [contract-review](engskills/skills/contract-review/SKILL.md) | [模块计划](examples/contract.json) |
| 已有失败用例及回执，判断具体谁来修哪个文件，或是否具备关单证据 | [repair-triage](engskills/skills/repair-triage/SKILL.md) | [失败回执](examples/repair.json) |
| 写入完成后遇到更正、重放、重启或回执丢失，设计并核对可观察的状态验收 | [state-write-acceptance](engskills/skills/state-write-acceptance/SKILL.md) | [写入契约](examples/state.json) |

三个入口来自 AgentGen 的构建与验收。 [AgentGen 脱敏验收案例](https://jjjjjamesshao.github.io/Tech-Know-How/cases/agentgen-acceptance.html) 展示原工单如何续跑，以及隔离容器如何验证回执丢失与并发批准。客户端开发实践贡献了五个完整的 Agent 工作流，以及从 PRD、演示稿和交接模板提炼出的第六个入口。所有样例均为合成数据。

## 两种用法

- **在终端或 CI 中执行。** 给一句任务和 JSON，获得检查、计划或证据核对结果。例如 `js-cli "回执丢失后重放会重复建单吗" -i examples/state.json`。只给材料也可以，如 `js-cli -i examples/contract.json`。输入支持 UTF-8 JSON 文件或标准输入 `-i -`。
- **把完整方法交给开发 Agent。** `js-cli --workflow "核对页面旅程的检查点覆盖"` 输出选中技能的本机入口和模板目录。五个原始技能保留角色约定、引用、脚本、测试和适配器。其中页面旅程附有安装器与 XCTest 适配，代码审查附有双通道协议与进程看护脚本。实际模型审查需配置相应模型，设备验证需连接项目 runner。CLI 的离线检查可以单独运行。[完整工作流](engskills/playbook/skills) · [四份模板](engskills/playbook/templates)

`js-cli --list` 列出全部技能及其输入键。`js-cli --guide "审查代码"` 显示所选离线检查器的输入格式。`--workflow` 返回适合 Agent 阅读的入口。首次使用请在克隆的仓库根目录运行示例。

## 如何读结果

本地路由器匹配任务里的中英文词组和 JSON 顶层字段。只有明确意图、还缺材料时，结果会提示所需字段及示例。如果目标与输入不符，CLI 提示补齐该目标的材料。出现多个候选时，可以把任务具体到当前要做的一个判断，或只交入这次要核对的材料。

| 退出码 | 输出状态 | 含义 |
| --- | --- | --- |
| 0 | `planned` 或 `passed` | 计划已生成，或本次检查已通过。在 CI 中用 `status`、`decision` 和证据范围决定是否放行。 |
| 1 | `blocked` | 找到了归属冲突、失败项或证据缺口。 |
| 2 | `needs_input`、`needs_clarification` 或 `invalid_input` | 还需提供材料、澄清任务或修正 JSON。 |

例如修复回执示例会给出 `ready_for_scoped_repair`，表示已有证据足以分派，原始用例仍然失败。状态写入示例只给契约时返回 `planned`。在自己的系统里实际执行验收，将绑定到该计划的测量值交回后，才能核对结果。

## 复现测试

```sh
python3 -m unittest discover -s tests -v
python3 -B -m unittest discover -s engskills/playbook/skills/page-journey-harness/scripts/tests -v
python3 -B -m unittest discover -s engskills/playbook/skills/page-journey-harness/assets/runtime -v
```

[中文图解与使用示例](docs/index.html)
