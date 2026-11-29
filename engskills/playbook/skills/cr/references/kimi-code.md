# 本机 Kimi Code 双重审查

此流程仍只由用户提示词调用 `$cr` 启动；CLI 是被主审显式调用的第二审查方，不是 hook。无需安装 orch 或新建通用运行器。

## 预检与身份

1. 解析当前环境的 `kimi` 可执行文件，通过 `--version` 与 `--help` 核对版本和参数。确认选用的客户端支持所需的非交互模式、Agent profile、技能目录和结构化输出。
2. 使用已授权的模型配置。只记录本轮可核实的模型别名、模型名称和提供方，保留凭据及完整配置在本机。
3. 默认沿用已确认的 Kimi 模型，调用时可用 `--model` 固定刚核实的 alias，避免过程中默认改变。不能因 CLI 叫 Kimi 就假定底层不同家族；实际路由身份未知或同家族时，记录独立性未确认。不要自行修改配置、注册提供方、登录或升级。

## 准备相同的原始输入

为本轮创建允许位置内的临时审查目录和一个**空的 skills 目录**。将确定的 diff、base/head、snapshot_id、完整变更清单、必要规则/契约、相关源码和测试提供给双方；附上 [审查协议](review-protocol.md) 中相同的优先级/阻塞标准，避免因评级口径不同制造分歧。优先使用可核对的源码快照；也可让两方只读同一稳定目标，并在结束时核对摘要。

Kimi 的 `source_root` 应指向该快照/目标；主审提供每个文件的原始内容或可读位置以及准确行号。新增/未跟踪文件也在清单内。完整复制源码前先限制到本次所需材料，不复制凭据、账号缓存、真实个人数据或构建产物。对依赖上下文不足的情况，让双方独立指出缺口，再补同样的原始材料，不用实现者自评代替源码。

首轮任务不包含 host-cr 的怀疑、结论、答案或期望 verdict。host-cr 的结果文件存放在 Kimi 输入目录之外；Kimi 完成前不要向 host-cr 展示其结果。双方分别完成全范围检查，不能把文件一分为二。

## 调用方式

使用本 Skill 的 [kimi-reviewer.md](kimi-reviewer.md) 作为显式 Agent profile，其工具白名单只有 Read/Grep/Glob，禁用子 Agent。`--skills-dir` 指向本轮空目录，避免递归加载 CR 或其他自动选择的 Skill。受限工具不等同于操作系统沙箱；仍需遵守执行权限，并前后核对目标未被更改。

用宿主进程工具/参数数组调用已解析的绝对可执行路径，工作目录为审查目录。等价参数为：

```text
KIMI_EXECUTABLE
  --agent-file ABSOLUTE_SKILL_DIR/references/kimi-reviewer.md
  --skills-dir EMPTY_SKILLS_DIR
  --model VERIFIED_KIMI_ALIAS
  --output-format stream-json
  -p REVIEW_TASK_TEXT
```

其中大写项由主审填入真实值，不是可直接执行的 shell 脚本。REVIEW_TASK_TEXT 包含 snapshot_id、source_root、原始 diff/清单/契约等输入，不能通过 shell 字符串拼接执行；较大输入先存文件，在短提示词中给出其准确绝对路径，由 Read 读取。不要把未经审阅的大段源码拼成命令。

- 新会话，不加 `--continue`、`--session` 或恢复旧上下文。
- 不加 `--auto`、`--yolo`。该版本的 `-p` 本身使用非交互 auto 权限；真正限制来自显式 profile 的工具白名单，不能靠一句“只读”或 `--plan`。`--plan` 与 `-p` 不兼容。
- 不注册、修改或借用 hook 触发 CR；不改 Kimi 的全局设置。遵守当前环境既有策略，不能为了跑通而关闭保护。
- 使用滚动 watchdog，**不设置总运行时长的硬超时**，不因5分钟、7分钟或其他总时长杀进程。使用本 Skill 的 `scripts/rolling-watchdog.py` 显式包装本次CLI命令；不注册hook、计划任务或常驻服务。
- 看门狗使用单调时钟，分别记录最后I/O与最后有效事件。完整的新Read/Grep/Glob调用、工具结果或回答事件视为活动；metadata心跳或重复相同内容不冒充有效进展。默认静默180秒提示关注、600秒提示疑似停滞，这些阈值仅告警，**不是终止条件**；后续有新事件就恢复running。
- 静默可能是模型计算或网络等待，不能仅凭无输出断言卡死。宿主用短轮询读取`status.json`，必要时检查进程状态；长时间无进展先说明情况，只有用户明确停止/取消时才终止本次拥有的进程组。不自动重启、重发或切模型；不结束用户其他Kimi工作。明确CLI错误或退出如实记录，是否完成仍按最终JSON判断。
- `run.json`记录原始退出码、总耗时、告警状态与取消来源；本地取消、监控异常和Kimi明确返回timeout须分别归因。出现本地等待/工具平台限制不能写成“Kimi返回超时”。只有实际进程失败等有依据的情况才考虑一次恢复，不循环直到通过。
- 分别捕获 stdout、stderr 和退出码；不要把 stderr 的 thinking 或进度当最终结论，也不要将它们复制进首轮对方输入。长任务用可恢复的运行会话/短轮询等待，不阻塞用户沟通。

## 判断是否完成

`stream-json` 是 JSONL 消息流，不是一个结果对象。对于以下事件结构，逐行 JSON 解码，在 role=assistant、tool_calls 为空/缺省且 content 为非空字符串的消息中取最终文本，再对整个 content 做 JSON 解码；末尾可能还有 role=meta、type=session.resume_hint，不能把“最后一行”当审查结果。保留原始输出用于核对，不用正则从任意花括号中猜结果。若版本消息形状不同，先核实实际事件结构，不套用未经确认的字段。

逐项核对：进程正常结束、最终结果完整可解析、snapshot_id 匹配、completion=completed、实际 coverage 覆盖本轮清单、无未处理关键材料缺口。CLI 退出 0 或模型自写“通过”不足以满足这些条件。进程超时、失败或输出不完整时，不把残留部分结果当成完整审查。

主审另外记录真实 CLI 版本、选定 alias/provider 与运行证据，将其绑定到该结果；模型返回的 source 字段不是身份凭证。Kimi 只读审查没有运行测试，主审负责按仓库规则执行必要验证，不能把 suggested_tests 当已通过。

默认失败结论遵循 SKILL.md：有确认问题为 REQUEST_CHANGES 并列缺口；无确认问题而缺少 Kimi/host-cr 完整结果或独立性核实时为 INCOMPLETE。只有两方完成且证据满足才可 APPROVE。

## 官方依据

- [命令与非交互执行](https://moonshotai.github.io/kimi-code/en/reference/kimi-command.html)：新会话、参数及输出模式。
- [Agent profile 和工具白名单](https://moonshotai.github.io/kimi-code/en/customization/agents.html)：显式 `--agent-file`、tools、subagents。
- [配置覆盖](https://moonshotai.github.io/kimi-code/en/configuration/overrides.html)：模型选择与现有配置的边界。

以上调用约定已对本机版本核实；升级后重新检查 help 与消息流，不沿用未经确认的字段或参数。

## 滚动运行器入口（2026-11-11）

用参数数组调用：`python3 <本Skill>/scripts/rolling-watchdog.py --output-dir <新证据目录> --cwd <审查目录> -- <KIMI_EXECUTABLE> ...已核实的受限参数`。需要时指定`--cancel-file <本轮停止标记路径>`；只有用户要求停止才创建该文件。输出目录必须全新，避免覆盖上轮原始证据。进程调用不再使用`subprocess.run(timeout=...)`或外层总时长deadline；宿主工具单次yield只决定多久返回控制，不等于终止运行。

运行器保存`stdout.jsonl`、`stderr.log`、`watchdog-events.jsonl`、`status.json`和最终`run.json`。它只负责观测和拥有进程的显式取消；无错误退出仍可能没有审查结论，调用者须继续核验完整输出、snapshot_id、coverage及completion。
