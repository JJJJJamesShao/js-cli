import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]


def invoke(*args, stdin=None):
    return subprocess.run(
        [sys.executable, "-m", "engskills", *args],
        input=stdin, cwd=ROOT, capture_output=True, text=True, check=False,
    )


class CommandLineTests(unittest.TestCase):
    def result(self, code, *args, stdin=None):
        process = invoke(*args, stdin=stdin)
        self.assertEqual(process.returncode, code, process.stderr or process.stdout)
        self.assertEqual(process.stderr, "")
        return json.loads(process.stdout)

    def test_automatic_dispatch_in_two_languages(self):
        cases = [
            ("检查哪些模块可以并行开发", "Which modules can be built concurrently?",
             "contract.json", "contract-review", "passed"),
            ("验收失败，该修哪个模块", "Who should fix the failed check?",
             "repair.json", "repair-triage", "passed"),
            ("回执丢失后重放会重复建单吗", "Will we charge twice after a lost receipt?",
             "state.json", "state-write-acceptance", "planned"),
            ("把 iOS 的这一条流程移植到安卓", "Port this iOS workflow to Android",
             "port.json", "ios-android-port", "planned"),
            ("核对页面旅程的检查点覆盖", "Check journey coverage",
             "journey.json", "page-journey-harness", "planned"),
            ("按 token 预算编排任务", "Schedule agents within the token budget",
             "orchestration.json", "cost-aware-orchestrator", "planned"),
            ("从缺陷清单追查根因", "Investigate the root cause of this bug report",
             "bug.json", "bug-triage-fix", "planned"),
            ("对这次变更做双模型代码审查", "Review this PR",
             "review.json", "cr", "planned"),
            ("把 PRD 和 HTML demo 拆成原生组件和验收矩阵", "Prepare a native UI handoff from the HTML demo",
             "handoff.json", "prd-ui-handoff", "planned"),
        ]
        for zh, en, file, skill, status in cases:
            for prompt in [zh, en]:
                with self.subTest(prompt=prompt):
                    result = self.result(0, prompt, "-i", "examples/" + file)
                    self.assertEqual((result["skill"], result["status"]), (skill, status))
                    self.assertEqual(result["routing"]["basis"], "task_and_input")

    def test_missing_artifact_identifies_skill_and_missing_key(self):
        result = self.result(2, "第一次扣款成功了但响应超时，重试会不会再次扣款")
        self.assertEqual(result["status"], "needs_input")
        self.assertEqual(result["required_key"], "state_contract")

    def test_does_not_silently_run_another_skill_when_input_disagrees(self):
        result = self.result(2, "检查模块依赖", "-i", "examples/state.json")
        self.assertEqual(result["skill"], "contract-review")
        self.assertEqual(result["status"], "needs_input")

    def test_no_task_routes_on_artifact_and_executes(self):
        result = self.result(0, "-i", "examples/contract.json")
        self.assertEqual(result["waves"], [["clock", "format"], ["dashboard"]])
        self.assertEqual(result["routing"]["basis"], "input_shape")

    def test_unclear_request_identifies_candidates(self):
        result = self.result(2, "看一下")
        self.assertEqual(result["status"], "needs_clarification")
        self.assertEqual(len(result["routing"]["candidates"]), 9)
        weather = self.result(2, "How is the weather? Run that twice")
        self.assertEqual(weather["routing"]["basis"], "unrecognized")

    def test_competing_intents_disambiguate_only_with_support(self):
        task = "检查模块依赖，然后设计重复入账验收"
        self.assertEqual(self.result(2, task)["routing"]["basis"], "ambiguous")
        resolved = self.result(0, task, "-i", "examples/state.json")
        self.assertEqual(resolved["routing"]["basis"], "input_resolved_intent")
        self.assertEqual(resolved["status"], "planned")
        both = '{"modules":[],"state_contract":{}}'
        self.assertEqual(self.result(2, task, "-i", "-", stdin=both)["routing"]["basis"], "ambiguous")
        self.assertEqual(self.result(2, "-i", "-", stdin=both)["routing"]["basis"], "ambiguous")

    def test_stdio_and_blocked_result(self):
        result = self.result(1, "-i", "-", stdin='\ufeff{"modules":[]}')
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["findings"][0]["code"], "invalid_modules")

    def test_rejects_invalid_json_before_routing(self):
        for raw in ('{}{}', '[]', '{"x":2,"x":3}', '{"x":NaN}', '{"x":1e100000}'):
            with self.subTest(raw=raw):
                self.assertEqual(self.result(2, "-i", "-", stdin=raw)["status"], "invalid_input")

    def test_list_and_packaged_guide(self):
        names = {s["name"] for s in self.result(0, "--list")["skills"]}
        self.assertEqual(names, {"repair-triage", "state-write-acceptance", "contract-review",
                                 "ios-android-port", "page-journey-harness", "cost-aware-orchestrator",
                                 "bug-triage-fix", "cr", "prd-ui-handoff"})
        for example in ["contract", "repair", "state", "port", "journey", "orchestration",
                        "bug", "review", "handoff"]:
            result = invoke("--guide", "-i", "examples/" + example + ".json")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(result.stdout.startswith("---\nname: "))

    def test_open_the_agents_full_workflow_by_intent(self):
        result = self.result(0, "把页面检查点组成测试旅程", "--workflow")
        entry = Path(result["entrypoint"])
        self.assertEqual(entry.parent.name, "page-journey-harness")
        self.assertTrue((entry.parent / "assets/adapters/PageJourneyHarness.swift").is_file())
        self.assertTrue((entry.parent / "scripts/install_harness.py").is_file())
        self.assertTrue((Path(result["templates"]) / "prd-ui-matrix.csv").is_file())
        self.assertNotEqual(result["entrypoint"], result["cli_guide"])
        simple = self.result(0, "重复写入验收", "--workflow")
        self.assertEqual(simple["entrypoint"], simple["cli_guide"])


if __name__ == "__main__":
    unittest.main()
