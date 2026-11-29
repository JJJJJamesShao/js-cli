import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from engskills.port_parity import run


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "port.json"


class PortParityTests(unittest.TestCase):
    def setUp(self):
        self.original = Path.cwd()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "project"
        self.root.mkdir()
        os.chdir(self.root)
        self.addCleanup(os.chdir, self.original)
        self.data = json.loads(EXAMPLE.read_text())
        self.plan = run(self.data)

    def file(self, name, content):
        data = content if isinstance(content, bytes) else json.dumps(content).encode()
        Path(name).write_bytes(data)
        return {"path": name, "sha256": hashlib.sha256(data).hexdigest()}

    def measured(self):
        contract = self.data["port_contract"]
        rows = {}
        for check in self.plan["checks"]:
            name = check["id"]
            rows[name] = {}
            for side in ("ios", "android"):
                key = name + "-" + side
                raw = self.file(key + ".capture", ("synthetic capture " + key).encode())
                point = {"run_id": "test-pair", "item_id": name, "platform": side,
                         "build": contract[side + "_build"], "fixture": check["fixture"],
                         "observed": check["expected"], "evidence_kind": check["required_evidence"],
                         "artifact": raw}
                rows[name][side] = self.file(key + ".json", point)
        return dict(self.data, port_receipt={"plan_id": self.plan["plan_id"], "run_id": "test-pair",
                                             "comparisons": rows})

    def test_plan_and_artifacts(self):
        self.assertEqual(self.plan["status"], "planned")
        self.assertEqual(self.plan["checks"][1]["required_evidence"], "recording")
        self.assertEqual(run(self.measured())["status"], "passed")

    def test_wrong_build_kind_outcome_run_fixture_or_platform(self):
        for field in ("build", "evidence_kind", "observed", "run_id", "fixture", "platform", "item_id"):
            with self.subTest(field=field):
                data = self.measured()
                pair = data["port_receipt"]["comparisons"]["cancel-drag"]
                original = json.loads(Path(pair["android"]["path"]).read_text())
                pair["android"] = self.file("updated.json", {**original, field: "something else"})
                self.assertEqual(run(data)["status"], "blocked")

    def test_mismatch_and_out_of_scope_artifact(self):
        data = self.measured()
        path = Path("dismiss-search-ios.capture")
        original = path.read_bytes()
        path.write_bytes(b"changed")
        self.assertTrue(any("SHA-256" in x for x in run(data)["issues"]))
        path.unlink()
        outside = self.root.parent / "other.capture"
        outside.write_bytes(original)
        path.symlink_to(outside)
        self.assertEqual(run(data)["status"], "blocked")
        pair = data["port_receipt"]["comparisons"]["dismiss-search"]
        for invalid in ("../other.json", "/tmp/unrelated.json", "a/../outside"):
            with self.subTest(path=invalid):
                pair["ios"]["path"] = invalid
                self.assertEqual(run(data)["status"], "blocked")

    def test_open_decision_and_incomplete_evidence_block(self):
        del self.data["port_contract"]["items"][0]["decision_ref"]
        self.plan = run(self.data)
        self.assertIn("dismiss-search", self.plan["pending_decisions"])
        data = self.measured()
        self.assertTrue(any("decision" in issue for issue in run(data)["issues"]))
        del data["port_receipt"]["comparisons"]["cancel-drag"]
        self.assertTrue(any("missing paired" in issue for issue in run(data)["issues"]))

    def test_reused_files_unknown_items_and_stale_plan(self):
        data = self.measured()
        rows = data["port_receipt"]["comparisons"]
        rows["new-item"] = rows["cancel-drag"]
        self.assertEqual(run(data)["status"], "blocked")
        del rows["new-item"]
        pair = rows["cancel-drag"]
        ios = json.loads(Path(pair["ios"]["path"]).read_text())
        android = json.loads(Path(pair["android"]["path"]).read_text())
        pair["android"] = self.file("mixed.json", {**android, "artifact": ios["artifact"]})
        self.assertTrue(any("independent artifacts" in issue for issue in run(data)["issues"]))
        data["port_contract"]["scope"] += " version two"
        self.assertEqual(run(data)["status"], "blocked")

    def test_invalid_contract(self):
        item = self.data["port_contract"]["items"][0]
        for bad in (None, {}, {"kind": {}}, {**item, "strategy": []}):
            with self.subTest(bad=bad):
                data = copy.deepcopy(self.data)
                data["port_contract"]["items"].append(bad)
                self.assertEqual(run(data)["status"], "blocked")
