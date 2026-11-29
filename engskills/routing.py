"""Select one built-in skill using task language and the artifact's outer shape."""
from dataclasses import dataclass
import re
import unicodedata


@dataclass(frozen=True)
class Skill:
    name: str
    summary: str
    input_key: str
    example: str
    phrases: tuple


SKILLS = (
    Skill("contract-review", "Review module ownership and execution order",
          "modules", "contract.json", (
              "module contract", "architecture plan", "module plan", "review architecture",
              "module dependencies", "dependency graph", "dependency cycle", "dependency order",
              "file ownership", "overlapping files", "in parallel", "paralleliz",
              "built concurrently", "cyclic dependencies", "file owners",
              "模块契约", "架构计划", "架构评审", "模块依赖", "依赖图", "依赖环", "循环依赖",
              "文件归属", "归属冲突", "模块划分", "依赖关系", "改同一个文件", "模块可以并行", "并行开发",
              "并行执行", "并行波次", "评审架构", "审查架构")),
    Skill("repair-triage", "Determine the next action from failure and retest receipts",
          "failure_receipt", "repair.json", (
              "failure receipt", "failed check", "repair scope", "which module failed",
              "retest receipt", "archive retest", "close the repair", "scope the fix",
              "who should fix", "public reproducer", "independent retest", "failed acceptance",
              "失败回执", "故障定位", "失败定位", "失败归因", "谁来修", "该修哪个", "失败怎么修", "定向回修",
              "独立复验", "归档复验", "复验回执", "故障回执", "修哪个模块", "交给谁修", "足以关单", "工单能否关闭",
              "是否可以关单", "验收失败")),
    Skill("state-write-acceptance", "Plan or evaluate observable state-write acceptance cases",
          "state_contract", "state.json", (
              "state contract", "state write", "state-write", "replay", "duplicate write",
              "receipt loss", "lost receipt", "lost acknowledgment", "read after write",
              "stale cache", "idempotenc", "double book", "book twice", "charge twice", "charged twice",
              "duplicate charge", "concurrent writes",
              "状态写入", "写入验收", "写后读", "重复入账", "重复写入", "重复建单",
              "丢回执", "回执丢失", "幂等", "重放", "并发写", "读到旧", "重复扣款",
              "重复提交", "再次扣款", "缓存过期")),
    Skill("ios-android-port", "Plan a cross-platform slice and verify parity against its source",
          "port_contract", "port.json", (
              "port to android", "ios to android", "cross-platform parity", "porting plan",
              "port this ios", "port the ios", "platform parity", "android migration",
              "跨端移植", "移植到安卓", "移植到 android", "移植到android", "安卓移植", "迁移到安卓",
              "双端对齐", "跨端一致性", "ios 转安卓", "ios 到 android", "ios 迁移到 android")),
    Skill("page-journey-harness", "Plan and verify UI journeys with ordered checkpoint evidence",
          "journey_contract", "journey.json", (
              "page journey", "journey coverage", "journey harness", "ui test harness", "ui journey",
              "checkpoint coverage", "end-to-end ui", "页面旅程", "页面测试", "旅程覆盖", "测试旅程",
              "旅程验收", "页面检查点", "检查点覆盖", "页面自动化测试", "页面测试覆盖")),
    Skill("cost-aware-orchestrator", "Schedule work within dependencies, available workers and budget",
          "orchestration", "orchestration.json", (
              "task orchestration", "agent budget", "token budget", "schedule agents", "model routing",
              "critical path", "schedule the work", "预算排期", "编排任务", "任务编排", "调度 agent",
              "编排 agent", "模型预算", "token 预算", "token预算", "关键路径", "多 agent 分工")),
    Skill("bug-triage-fix", "Investigate a reported defect from reproduction through regression checks",
          "bug_report", "bug.json", (
              "bug report", "triage a bug", "bug triage", "root cause", "root-cause", "reproduce the bug",
              "diagnose a bug", "regression fix", "排查缺陷", "排查 bug", "排查bug", "缺陷定位",
              "缺陷修复", "缺陷分诊", "查根因", "根因", "复现这个问题", "缺陷清单", "bug 清单")),
    Skill("cr", "Review a change against independent evidence for the same source snapshot",
          "change_review", "review.json", (
              "code review", "review the diff", "review this pr", "review this pull request",
              "review the patch", "review the change", "dual review", "审查代码", "代码审查",
              "代码评审", "审查这份 diff", "审这段改动", "双模型审查", "增量复审", "审一下这个 pr")),
    Skill("prd-ui-handoff", "Map product requirements and a demo to native components, states and checks",
          "ui_handoff", "handoff.json", (
              "prd", "html demo", "ui handoff", "design handoff", "native components",
              "验收矩阵", "前端交接", "交互状态矩阵", "需求转界面", "设计稿转原生", "分镜转代码",
              "需求转组件", "界面交接", "原生组件", "产品分镜")),
)


def _matched(task, phrase):
    if phrase.isascii():
        suffix = r"[a-z]*" if phrase in ("paralleliz", "idempotenc") else r"(?:s|es|ed|ing)?"
        if len(phrase) <= 3:
            suffix = ""
        pattern = r"(?<![a-z0-9])" + re.escape(phrase) + suffix + r"(?![a-z0-9])"
        return bool(re.search(pattern, task))
    return phrase in task


def choose(task, data):
    """Return (skill or None, route evidence). Never guess between competing goals."""
    task = " ".join(unicodedata.normalize("NFKC", task).casefold().split())
    hits = {s.name: [p for p in (s.name, *s.phrases) if _matched(task, p)] for s in SKILLS}
    requested = [s for s in SKILLS if hits[s.name]]
    supplied = [s for s in SKILLS if s.input_key in data]
    if len(requested) == 1:
        skill = requested[0]
        reason = "task_and_input" if skill in supplied else "task"
        return skill, {"basis": reason, "matched": hits[skill.name]}
    if requested:
        plausible = [s for s in requested if s in supplied]
        if len(plausible) == 1:
            skill = plausible[0]
            return skill, {"basis": "input_resolved_intent", "matched": hits[skill.name]}
        return None, {"basis": "ambiguous", "candidates": [s.name for s in requested]}
    if len(supplied) == 1:
        skill = supplied[0]
        return skill, {"basis": "input_shape", "matched": [skill.input_key]}
    return None, {"basis": "ambiguous" if supplied else "unrecognized",
                  "candidates": [s.name for s in supplied or SKILLS]}
