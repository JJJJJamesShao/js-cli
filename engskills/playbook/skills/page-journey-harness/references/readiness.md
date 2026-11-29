# 构建前的语义资料门禁

资料检查不要求固定文件名，也不把所有历史 PRD 自动算进当前范围。优先用户最新确认，再核对项目内需求、设计、开发和测试资料的一致性。

| 角色 | 必须能回答的主题 | 常见等价来源 |
|---|---|---|
| `prd` | `scope` 本次做/不做什么；`flows` 页面与业务前置/分支；`acceptance` 能观察并断言什么 | PRD、已确认切片、spec JSON、需求单快照 |
| `design` | `layout` 布局与尺寸/响应式；`interactions` 按钮/输入/导航/手势；`states` 适用的加载/空/错误/键盘/权限状态 | 设计规范、设计稿导出、交互说明、项目设计系统 |
| `development` | `stack` 架构与框架；`commands` 可执行的启动/构建入口；`conventions` 编码/模块/环境约定 | README、AGENTS、开发规范、包或工程配置 |
| `testing` | `environment` 平台/设备/环境；`fixtures` 真实与模拟边界及重置方式；`verification` 命令、通过标准、证据要求 | 测试规范、现有测试入口/配置/代码、验收文档 |

这是 harness 安装所需最小信息，不要求另做一整套公司规范。对该项目确实不适用的状态，引用范围依据与原因；产品选择不明确不能自行填“不适用”。链接/截图可以补充设计证据，readiness 的 hash 源必须是目标项目内可复核的资料（获授权后整理快照，注明原始来源）。发现脚本只是候选目录，JSON/PDF/图片等未列出也可实际审阅后引用。

缺项时输出 `status: "blocked"` 和具体缺口，如“有页面外观图，但没有输入失败与键盘退出规则”；列出会影响哪个页面和哪项检查。不要在阻塞状态调用 install，也不要先生成模板再补审批。可以补写已有确认事实，未知决定留给用户确认；确认结果存入项目等价规范后重审。

完成后的 JSON 形状如下，示例中的路径/摘要/总结必须替换成实际审阅所得；不得原样作为有效报告：

```json
{
  "schema_version": 1,
  "project_root": "/absolute/target/project",
  "reviewed_at": "actual ISO-8601 timestamp",
  "status": "ready",
  "missing": [],
  "conflicts": [],
  "roles": {
    "prd": {
      "status": "complete",
      "sources": [{"path": "docs/prd.md", "sha256": "actual SHA-256"}],
      "evidence": [
        {"topic": "scope", "summary": "具体描述本次页面和不包含的业务范围。", "source": "docs/prd.md", "locator": "# 本轮范围"},
        {"topic": "flows", "summary": "具体描述页面顺序、门禁和异常分支。", "source": "docs/prd.md", "locator": "# 核心流程"},
        {"topic": "acceptance", "summary": "具体描述能映射到检查点的可观察标准。", "source": "docs/prd.md", "locator": "# 验收标准"}
      ]
    }
  }
}
```

其他三个角色同形状，并覆盖表中全部主题。审阅摘要不能只写“文件存在/已阅读/通过”，应写出读到的约束和适用范围。引用准确章节或行号；同一文件可为多个角色提供证据。hash可用 Python `hashlib.sha256(Path(path).read_bytes()).hexdigest()` 计算。安装器要求所有角色 complete，来源仍存在且 hash 一致；绝对路径、项目外引用、缺失或改变的来源均阻塞。

`readiness.json` 会随安装存入目标项目，运行前再次核对来源变化。规范改变后重审受影响内容，更新具体结论和摘要，不只是机械替换 hash。安装或重装成功均不等于已完成测试接入。
