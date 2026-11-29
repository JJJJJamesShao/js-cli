# 接入项目的页面旅程 harness

只有 PRD、设计、开发与测试语义审阅完整后才安装。目录中 `readiness.json` 保存审阅依据；源文件变化须重审。复制文件成功后，继续完成真实测试接入，不能把空计划当交付。

## 项目文件

- `coverage.py`：无第三方依赖的计划/证据门禁与 CLI。
- `verify.py`：按项目配置调用已有 runner、冻结来源、归档本轮日志、正规化证据并运行门禁。
- `xcresult_evidence.py`：将真实 XCTest summary 与导出附件的所属关系转换为通用证据。
- `plan.json`、`config.json`：项目拥有的执行计划和命令；安装初始状态为 `integration_required`。
- `adapters/PageJourneyHarness.swift`：仅 XCTest 安装包含的共享基类，需加入真实 UI test target。

每个旅程代表兼容初始状态的一次页面通行。先明确该页进入条件、专项和离开后状态；按钮、键盘、旋转等在原页完成，再进入下一页。长响应、破坏性动作放到合适的末尾。恢复状态使用现有产品动作，不在独立 test 之间共享进程，也不依赖方法名排序。

把旧专项映射到新 checkpoint 并保留行为断言。检查点的 `requirement_refs` 引用目标项目 PRD/验收 ID；`checks` 写实际观察行为。不同 fixture 或冷启动语义单独列旅程。默认 `launch_budget: 1`；真正跨启动用例可以更高，但必须有明确 `isolation_reason`，不能为每个专项重启找借口。

## 计划与证据契约

计划 schema_version=1、readiness_status=ready，非空 `journeys`，每项至少包含：

```json
{"id":"Pages/testMainJourney","launch_budget":1,"checkpoints":[{"id":"HOME-INPUT","page":"home","requirement_refs":["AC-INPUT"],"checks":["外点收键盘并保留输入草稿"]}]}
```

这只是字段示例，未附带能冒充业务通过的 sample test。每个 checkpoint ID 稳定且唯一，旅程内部检查点按页面操作顺序登记；suite的各旅程彼此独立。

正规化证据含 schema_version=1、source_digest/source_digest_after、runner `{exit_code,total,passed,failed,skipped}` 和 `journeys`。每个旅程含 `id,status,launch_count,checkpoints`；每个检查点含 `id,status`。`adapter_errors` 非空直接阻塞。证据必须来自这次真实 runner/附件，不可由配置直接复制成 passed。失败或未运行的下游检查点保持未覆盖；缺失、重复、乱序、错归属、跳过、超预算、源码变化均失败。

XCTest 走真实 summary 和 attachment manifest；其他框架要从其自身报告/附件实现正规化，保留真实 test ID 的归属。不要声称附带了所有框架的适配器。没有可核验的所属及结果就报告尚未完成接入。

## 执行配置

配置 schema_version=1、readiness_status=ready，`plan` 和 `readiness` 为项目相对路径，`source.include` 明确产品、测试和规范源码范围，`source.exclude` 排除产物/缓存；`commands` 为按序执行的 `{name,argv,timeout_seconds}`，不经 shell。采用现有标准入口与项目专属设备，不自选全局环境或清空设备。

`evidence_command` 同样指定 argv/timeout_seconds，可使用字面占位 `{run_dir}`、`{source_digest}`、`{source_digest_after}`、`{runner_exit_code}`。其结果写入全新 `{run_dir}/evidence.json`。运行目录为 `artifacts/page-journeys/<run-id>/`，保留日志、实际命令、摘要和 coverage。XCTest 的 summary/附件必须来自当轮结果，配置正常化命令时核对适配器 `--help`。

运行入口：

```sh
python3 -B .harness/page-journeys/verify.py --project . --config .harness/page-journeys/config.json
```

现有标准验收脚本可调用该入口或直接接入 coverage 门禁；选一种主要执行方式，避免复制流水线重复跑全套。安装路径下的说明并不会自动接管现有验收，必须实际修改适用入口并执行验证。

超时保留部分输出，报告环境/执行异常与未覆盖；不自动加大业务窗口、删除断言或重发未知副作用。UI专项合成测试、真实接口、视觉和硬件各按实际范围报告。启动计数只证明结构变化，不自动推算费用或耗时收益。
