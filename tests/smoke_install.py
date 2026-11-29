"""Smoke-test the installed js-cli executable and its packaged resources outside the checkout."""

import hashlib
import json
from pathlib import Path
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
PUBLIC_PLAYBOOK = ROOT / "engskills" / "playbook"


def cli(working_dir, *args):
    return subprocess.check_output(["js-cli", *args], cwd=working_dir, text=True)


def main():
    with tempfile.TemporaryDirectory() as working_dir:
        skills = {s["name"]: s for s in json.loads(cli(working_dir, "--list"))["skills"]}
        exercised = set()
        for example in sorted((ROOT / "examples").glob("*.json")):
            args = ("--input", str(example))
            result = json.loads(cli(working_dir, *args))
            name = result["skill"]
            assert result["status"] in ("planned", "passed"), result
            assert skills[name]["input_key"] in json.loads(example.read_text(encoding="utf-8"))
            guide = cli(working_dir, "--guide", *args)
            assert "name: " + name + "\n" in guide, name
            workflow = json.loads(cli(working_dir, "--workflow", *args))
            assert Path(workflow["entrypoint"]).is_file(), name
            assert ROOT not in Path(workflow["entrypoint"]).resolve().parents, "source checkout was used"
            exercised.add(name)
        assert exercised == set(skills), exercised
        installed = Path(workflow["templates"]).parent
        for original in PUBLIC_PLAYBOOK.rglob("*"):
            if not original.is_file() or "__pycache__" in original.parts:
                continue
            relative = original.relative_to(PUBLIC_PLAYBOOK)
            assert hashlib.sha256(original.read_bytes()).digest() == hashlib.sha256(
                (installed / relative).read_bytes()).digest(), relative
        print(f"Installed CLI executed all {len(exercised)} skills and verified the portable workflows.")


if __name__ == "__main__":
    main()
