# XCTest 接入与证据

本参考适用于已有 XCTest UI target。可复用模板是 `assets/adapters/PageJourneyHarness.swift`；它只负责启动预算、具名活动和证据，不含产品页面、fixture、设备、业务断言或可被发现的示例测试。基类没有 `test` 方法。其他语言和框架可以按同一旅程与证据契约适配，但本 skill 只附带原生 XCTest 模板；未实现的适配不能宣称已支持或已验证。

## 接入前先判定 readiness

执行 runtime install、复制模板到项目、修改 target、生成执行计划或运行产品测试前，先读取并语义核对项目已有资料：

| 资料 | 需要能够回答的问题 |
|---|---|
| PRD / 用户确认范围 | 页面路径、关键业务状态、边界与本次范围是什么？ |
| 设计规范 | 各页有哪些可观察交互、输入/键盘/滚动/布局要求，哪些状态需要设计签收？ |
| 开发约定 | 真实页面入口、注入方式、状态归属、网络与持久化语义在哪里定义？ |
| 测试环境 | 可用 target/scheme、受登记设备、工具链、测试账户或fixture，以及真实/模拟边界是什么？ |
| 验收规范 | 哪些断言必须保留，完整与局部覆盖如何判定，证据、源码摘要和未覆盖项如何记录？ |

仅有同名文件、空壳章节或历史通过不代表语义齐全。缺少资料或无法回答相关问题时，只报告 readiness 缺口、现有来源及需要补充的内容；不 install runtime，不搭建项目 harness，不推测页面行为，不伪造 PRD/设计/环境/验收规范。可读取已有证据帮助定位缺口；缺失资料本身不构成新增开发授权。

## 组织页面旅程

- 在原 UI target 内整合模板，保留项目现有 scheme、签名和环境约定。若项目已有测试基类，把这些能力合入原基类，避免多重生命周期或两套 app 实例。
- 一个 concrete `test` 方法是一条独立旅程。默认最多启动一次 App；进入某页后完成兼容的点击、输入、键盘、滚动、旋转及边界检查，再向下一页移动。
- 用 `checkpoint(id, body)` 包住真实操作与断言。ID 来自项目计划，保持稳定；检查点不能嵌套或重复。不要把截图、空闭包或“到过该页”当业务通过。
- 不同 fixture、初始状态、冷启动或持久化语义可独立建旅程。只有确需同一旅程内多次启动的语义，才覆盖 `maximumLaunchCount`，同时在项目计划与验证器声明对应预算；不为运行专项而放宽预算。
- 同进程复位使用实际页面操作，并验证消息、草稿、焦点、队列、滚动位置、方向及异步请求等相关状态。不要依赖 XCTest 的执行顺序、跨 test 共享 App 进程、上一用例的登录态或上一用例是否通过。
- 保留原断言语义并建立迁移对应关系；合并允许减少函数数，不能降低实际检查。长文本与离屏内容尤其容易改变后续点击位置和可访问性节点数量，按实际页面状态设置前置条件。

模板的 `launch(arguments:environment:)` 不注入任何 flags，不推断初始页面就绪；项目旅程负责使用已有入口、配置允许的 fixture，并断言真实初始状态。所有启动经此方法或已有基类的同等记账入口，不能直接调用 `app.launch()` 绕过启动预算。`makeApplication()` 可适配已有 App 选择机制。基类在 `setUpWithError` 清空自己的运行内计数，结束时终止本旅程 App，避免把局部复位变成跨 test 隐式依赖。

## 附件契约

每个 `XCTContext` 活动使用检查点 ID 命名。JSON 附件使用 `public.json` 并保留 `.keepAlways`：

| 附件名称 | schema_version=1 的字段 |
|---|---|
| `harness-checkpoint-` 加检查点 ID | `checkpoint_id`、`journey`、`status`、`launch_count`、`duration_seconds` |
| `harness-journey-` 加转换后的旅程名 | `journey`、`status`、`launch_count`、`checkpoint_ids` |

`journey` 是 concrete class / test method。附件名称中旅程的 `/` 转为 `-`，JSON 内仍保留原值。`status` 仅为 `passed` 或 `failed`；`checkpoint_ids` 只列实际完成并通过的检查点，不能预填计划列表。持续时间使用单调时钟。重复执行相同检查点不得用覆盖附件掩盖。

模板默认 `continueAfterFailure = false`。普通断言失败或 Swift 抛错会使检查点失败；若 XCTest 中断闭包，teardown 为尚未结束的检查点补失败附件。失败时保留屏幕截图和可取得的 App accessibility tree；App 已退出时明确说明没有树。若 runner 或 App 进程崩溃导致 teardown 也未执行，附件可能缺失，验证器必须拒绝完整通过并把缺失项报告为未覆盖。不要补写通过附件修复测试结果。

JSON 是索引证据，不能独立授予通过。失败后的尚未执行检查点通过“计划所需集合减去实际成功集合”列为未覆盖。即使所有附件显示通过，只要实际 xcresult 有失败/跳过、旅程不匹配、证据缺失、源码不稳定或命令未成功，整体不能算完整通过。预期失败机制不能用于把要求覆盖的失败包装成成功；该类诊断应单独标明目的。

## 环境、执行与归属

使用项目已登记且获准使用的设备与进程级 `DEVELOPER_DIR`，不要改全局 `xcode-select`、擦除模拟器或改用户设备来省准备时间。保留现有完整/局部入口；局部执行只证明所选旅程和检查点，不升级成两机或全流程通过。

冻结本轮源码、测试、计划、脚本与相关语义文档后再运行。每个 run 保存原始命令、工具链、设备、开始/结束时间、退出码、日志、真实 xcresult、导出的附件和实际 `test-results summary`；manifest 关联同一个 run 的源码前后摘要、计划、所选范围及证据路径。不能混用不同 run、不同设备或旧摘要的附件补齐缺口。验证期间不并行写源码或文档；结果后又改文件时如实保留旧摘要归属。

长时间等待可能来自 XCTest 动画/空闲检测、设备或 runner，不能仅凭超时归因为业务失败。保存失败日志、活动与设备状态后，区分测试基础设施和业务断言的实际观察；根因未知就写未知。不要自动重发结果未知的业务请求或重跑整旅程来掩盖失败。确需修复后复查时创建新 run，保留原失败证据，按项目重跑规则选择实际范围。

## 模板校验的边界

可用本机选定 Xcode 的 iOS Simulator SDK 和其 Developer XCTest frameworks 对模板做独立 `swiftc -typecheck`，命令的 SDK、target triple、framework 搜索路径均从该工具链实际解析；除 Developer 的 `Library/Frameworks`（`-F`）外，也加入平台 Developer 的 `usr/lib`（`-I`），以加载 XCTest 的 Swift overlay；不需要为此构建业务 App，也不应启动业务流程。记录真实命令和结果。

独立 typecheck 仅证明该编译器接受模板，不证明项目 target membership、XCTest discovery、权限/签名、附件导出、失败中断处理或任何页面行为通过。接入后仍需用项目已有验证入口验证真实旅程、一次启动预算、失败留证与缺失检查点识别，再核对实际 xcresult 与 manifest。环境不具备 XCTest 或 iOS SDK 时明确记录未校验，不输出伪造的编译或业务通过。
