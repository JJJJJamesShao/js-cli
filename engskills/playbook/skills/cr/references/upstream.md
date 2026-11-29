# 来源与改编边界

来源仓库：[yanyaoer/orch-cli](https://github.com/yanyaoer/orch-cli)，调研日期 2026-11-09，固定源码版本 `1353e4eb8a15c62fa3418c080f23473346c5f4da`。

本 Skill 用自己的提示词表达审查方法，没有复制 CLI 的实现、运行器或上游完整提示词。上游源码只作为设计依据，不作为本 Skill 的运行依赖。

| 提炼机制 | 固定版本依据 | 本 Skill 的处理 |
| --- | --- | --- |
| 同一目标的独立交叉审查 | [src/commands/fanout.ts](https://github.com/yanyaoer/orch-cli/blob/1353e4eb8a15c62fa3418c080f23473346c5f4da/src/commands/fanout.ts#L21) | 按用户要求改为默认必需的宿主 CR + 本机 Kimi Code，首轮互盲、同一范围；缺少一方不算双重验证完成。 |
| 阻塞/非阻塞、位置、复现和建议测试 | [src/schema.ts](https://github.com/yanyaoer/orch-cli/blob/1353e4eb8a15c62fa3418c080f23473346c5f4da/src/schema.ts#L321) | 保留信息结构；报告遵守宿主/用户格式，不使用 orch 的 schema 名或假造 run_id。 |
| 旧裁定、增量复审、新证据与收敛 | [src/mail-cli.ts](https://github.com/yanyaoer/orch-cli/blob/1353e4eb8a15c62fa3418c080f23473346c5f4da/src/mail-cli.ts#L724) | 稳定问题 ID 和处置记录；默认最多三轮，达到预算仍保留真实未通过状态。 |
| 不确定结果不能自动接受 | [src/review-auto.ts](https://github.com/yanyaoer/orch-cli/blob/1353e4eb8a15c62fa3418c080f23473346c5f4da/src/review-auto.ts#L83) | 加 INCOMPLETE，保留失败、缺失、矛盾与超时事实。 |
| 快照绑定、不同 reviewer 不隐式替代 | [docs/development-workflow-hardening.md](https://github.com/yanyaoer/orch-cli/blob/1353e4eb8a15c62fa3418c080f23473346c5f4da/docs/development-workflow-hardening.md#L24) | 主审前后核对源码版本，工作区记录内容摘要；自有适配同时核对远端 PR base/head，不把提示词约定宣称为文件锁或沙箱强制保障。 |
| 命令证据与执行成功语义分离 | [drivers/driver-common.ts](https://github.com/yanyaoer/orch-cli/blob/1353e4eb8a15c62fa3418c080f23473346c5f4da/drivers/driver-common.ts#L125) | passed / failed / not_run，未运行退出码为 null；实际核对断言与目标版本。 |

自有适配：显式提示词触发、`allow_implicit_invocation: false`、默认只审查、受授权约束的可选修复、P0–P3、HTML 项目格式适配。2026-11-09 用户追加要求本机 Kimi Code 双重验证，因此加入默认必需的双通道、互盲输入、独立身份核实与分歧裁定。这些不宣称是上游原有行为。Kimi 兼容方式见 [kimi-code.md](kimi-code.md)。

未迁移：hook、mail bus、daemon、provider driver、sandbox/锁实现、自动镜像评论、自动决策执行、部署和全套任务编排。此 Skill 不注册任何事件入口，也不依赖这些能力。即使环境已有其他 hook，本 Skill 也不改动或借用它们触发 CR。

更新时对照新版本重新核实方法；不要把上游安装命令、调度配置或源码中的提示词直接变成本地指令。日常审查无需访问上游。
