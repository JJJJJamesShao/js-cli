import unittest

from engskills.contract_review import run


def module(name, files=None, dependencies=None, **extra):
    return {"id": name, "files": [name + ".py"] if files is None else files,
            "depends_on": [] if dependencies is None else dependencies, **extra}


class ContractReviewTests(unittest.TestCase):
    def assert_blocked(self, modules, code):
        result = run({"modules": modules})
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["waves"], [])
        matching = [row for row in result["findings"] if row["code"] == code]
        self.assertTrue(matching, result)
        self.assertTrue(all(row["message"] and row["location"] for row in matching))

    def test_waves_include_all_components_in_stable_order(self):
        plan = [module("report", dependencies=["source", "normalize"]), module("source"),
                module("normalize", dependencies=["rules"]), module("rules")]
        self.assertEqual(run({"modules": plan}),
                         {"status": "passed", "findings": [],
                          "waves": [["rules", "source"], ["normalize"], ["report"]]})

    def test_conflicting_file_owners(self):
        for files in (["SRC/table.py", "src/TABLE.py"], ["src/café.py", "src/cafe\u0301.py"]):
            with self.subTest(files=files):
                self.assert_blocked([module("data", [files[0]]), module("ui", [files[1]])],
                                    "duplicate_owner")
        self.assert_blocked([module("data", ["src/table.py", "src/table.py"])], "duplicate_owner")

    def test_parent_collisions_in_both_orders(self):
        for files in (["app", "APP/main.py"], ["APP/main.py", "app"]):
            with self.subTest(files=files):
                self.assert_blocked([module("app", files)], "overlapping_paths")
        result = run({"modules": [module("a", ["source"]), module("b", ["sourcecode/main.py"])]})
        self.assertEqual(result["status"], "passed")

    def test_exact_relative_files(self):
        for value in (None, "", " ", "/abs", "./x", "a/../b", "src//a", "src/a/", "a\\b",
                      "C:/x", "src/.GiT/index", ".gitmodules", "line\nx", "src/*.py", "src/[abc]"):
            with self.subTest(value=value):
                self.assert_blocked([module("data", [value])], "invalid_path")

    def test_invalid_module_shapes(self):
        for data in ([], {}, {"modules": {}}, {"modules": []}, {"modules": [None]}, {"modules": [{"id": []}]}):
            with self.subTest(data=data):
                self.assertEqual(run(data)["status"], "blocked")
        self.assert_blocked([module("a"), module("a")], "duplicate_module")
        self.assert_blocked([module("a", files=[])], "missing_files")
        self.assert_blocked([{"id": "a", "files": ["a.py"]}], "invalid_dependencies")

    def test_dependency_errors(self):
        self.assert_blocked([module("a", dependencies=["a"])], "self_dependency")
        self.assert_blocked([module("a", dependencies=["x"])], "unknown_dependency")
        self.assert_blocked([module("a"), module("b", dependencies=["a", "a"])], "duplicate_dependency")
        self.assert_blocked([module("a", dependencies=[{}])], "invalid_dependency")
        self.assert_blocked([module("a", dependencies=["b"]), module("b", dependencies=["c"]),
                             module("c", dependencies=["a"]), module("independent")], "dependency_cycle")

    def test_fuller_manifest_checks(self):
        self.assert_blocked([module("root", layer="base")], "invalid_layer")
        self.assert_blocked([module("root", contract="   ")], "invalid_contract")
        self.assert_blocked([module("root", layer="foundation", dependencies=["feature"]),
                             module("feature", layer="domain")], "layer_violation")
        self.assertEqual(run({"modules": [module("root", layer="foundation", contract="Read a line."),
                                          module("feature", layer="domain", dependencies=["root"])]})["status"],
                         "passed")
