"""Command-line entry point; input is JSON data and execution is local."""
import argparse
from importlib import resources
import json
import math
import sys

from . import (bug_triage, change_review, contract_review, cost_orchestrator, journey_harness,
               port_parity, prd_handoff, repair_triage, state_write)
from .routing import SKILLS, choose

HANDLERS = {
    "contract-review": contract_review.run,
    "repair-triage": repair_triage.run,
    "state-write-acceptance": state_write.run,
    "ios-android-port": port_parity.run,
    "page-journey-harness": journey_harness.run,
    "cost-aware-orchestrator": cost_orchestrator.run,
    "bug-triage-fix": bug_triage.run,
    "cr": change_review.run,
    "prd-ui-handoff": prd_handoff.run,
}


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result


def invalid_constant(value):
    raise ValueError("invalid JSON number: " + value)


def finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        invalid_constant(value)
    return number


def read_artifact(path):
    options = dict(object_pairs_hook=unique_keys, parse_constant=invalid_constant, parse_float=finite_float)
    if path == "-":
        data = json.loads(sys.stdin.read().removeprefix("\ufeff"), **options)
    else:
        with open(path, encoding="utf-8-sig") as stream:
            data = json.load(stream, **options)
    if not isinstance(data, dict):
        raise ValueError("expected one JSON object")
    return data


def report(payload, code):
    message = json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)
    print(message.encode("utf-8", "backslashreplace").decode("utf-8"))
    return code


def main(argv=None):
    parser = argparse.ArgumentParser(prog="js-cli",
        description="Select an engineering skill from a task or JSON artifact and run it locally.")
    parser.add_argument("task", nargs="?", default="", help="short English or Chinese task description")
    parser.add_argument("-i", "--input", metavar="FILE", help="JSON artifact; use - for stdin")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--list", action="store_true", help="list built-in skills and their input keys")
    modes.add_argument("--guide", action="store_true", help="show the selected skill's instructions")
    modes.add_argument("--workflow", action="store_true",
                       help="locate the selected Agent workflow, references and templates")
    args = parser.parse_args(argv)
    if args.list:
        return report({"skills": [{"name": s.name, "summary": s.summary, "input_key": s.input_key}
                                  for s in SKILLS]}, 0)
    try:
        data = read_artifact(args.input) if args.input else {}
    except (OSError, ValueError, RecursionError) as err:
        return report({"status": "invalid_input", "reason": str(err)}, 2)
    skill, route = choose(args.task, data)
    if skill is None:
        return report({"status": "needs_clarification", "routing": route,
                       "hint": "Describe one task or supply a JSON artifact with its expected input key."}, 2)
    package = resources.files("engskills")
    guide = package / "skills" / skill.name / "SKILL.md"
    if args.guide:
        print(guide.read_text(encoding="utf-8"))
        return 0
    result = {"skill": skill.name, "routing": route}
    if args.workflow:
        playbook = package / "playbook"
        workflow = playbook / "skills" / skill.name / "SKILL.md"
        entry = workflow if workflow.is_file() else guide
        return report({**result, "entrypoint": str(entry), "cli_guide": str(guide),
                       "templates": str(playbook / "templates")}, 0)
    if skill.input_key not in data:
        return report({**result, "status": "needs_input", "required_key": skill.input_key,
                       "example": "examples/" + skill.example,
                       "hint": "Supply --input FILE, or add --guide for the selected skill's contract."}, 2)
    outcome = HANDLERS[skill.name](data)
    return report({**result, **outcome}, 0 if outcome["status"] in ("planned", "passed") else 1)
