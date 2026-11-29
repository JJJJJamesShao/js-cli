"""Check the traceability of a PRD, approved storyboard and native UI handoff."""

import hashlib
from html.parser import HTMLParser
import json


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _records(value, name):
    if not isinstance(value, list) or not value:
        raise ValueError(f"{name} must be a nonempty array")
    rows = {}
    for item in value:
        if not isinstance(item, dict) or not _text(item.get("id")) or item["id"] in rows:
            raise ValueError(f"{name} needs distinct nonempty IDs")
        rows[item["id"]] = item
    return rows


def _refs(row, key, catalog):
    values = row.get(key)
    if (not isinstance(values, list) or not values or not all(_text(k) and k in catalog for k in values)
        or len(set(values)) != len(values)):
        raise ValueError(f"{row['id']}.{key} needs distinct references to declared {key}")
    return values


class _Markers(HTMLParser):
    _void = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self):
        super().__init__()
        self.stack = []
        self.states = set()
        self.components = set()
        self.actions = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        state, component = self.stack[-1][1:] if self.stack else (None, None)
        if "data-state" in attrs:
            state, component = attrs["data-state"], None
            self.states.add(state)
        if "data-component" in attrs:
            component = attrs["data-component"]
            self.components.add((state, component))
        if "data-action" in attrs:
            self.actions.add((state, component, attrs["data-action"]))
        if tag not in self._void:
            self.stack.append((tag, state, component))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self._void:
            self.handle_endtag(tag)


def _matrix(spec):
    if not all(_text(spec.get(key)) for key in ("platform", "baseline", "entry_state")):
        raise ValueError("declare a target platform, source baseline and entry_state")
    sources, components, states, requirements, actions = [
        _records(spec.get(key), key) for key in ("sources", "components", "states", "requirements", "actions")
    ]
    if spec["entry_state"] not in states:
        raise ValueError("entry_state must name a declared state")
    for source in sources.values():
        if not all(_text(source.get(k)) for k in ("kind", "revision", "locator")):
            raise ValueError(f"{source['id']} needs a source kind, revision and locator")

    def source_for(row, kinds):
        key = row.get("source")
        if not _text(key) or key not in sources:
            raise ValueError(f"{row['id']} references an unknown source")
        source = sources[key]
        if source["kind"] not in kinds or source.get("approved") is not True:
            raise ValueError(f"{row['id']} needs approved {'/'.join(kinds)} evidence")
        return source

    for requirement in requirements.values():
        source_for(requirement, ("prd",))
        if not _text(requirement.get("checkpoint")):
            raise ValueError(f"{requirement['id']} needs an observable checkpoint")
    for component in components.values():
        if not all(_text(component.get(k)) for k in ("native", "adaptation")):
            raise ValueError(f"{component['id']} needs a native control and platform adaptation")
    for state in states.values():
        source_for(state, ("demo", "screenshot"))
        _refs(state, "components", components)

    edges = {name: set() for name in states}
    covered, matrix = set(), []
    for action in actions.values():
        name = action["id"]
        required = ("from", "to", "trigger", "precondition", "mode", "platform_check")
        if not all(_text(action.get(k)) for k in required):
            raise ValueError(f"{name} is missing a state, trigger, precondition, mode or platform_check")
        origin, target = action["from"], action["to"]
        if origin not in states or target not in states:
            raise ValueError(f"{name} references an unknown from/to state")
        state = states[origin]
        control = action.get("component")
        if not _text(control) or control not in state["components"]:
            raise ValueError(f"{name} needs an operable component visible in {origin}")
        mode = action["mode"]
        if mode not in ("local", "read", "write"):
            raise ValueError(f"{name}.mode must be local, read or write")
        edges[origin].add(target)
        contract = None
        if mode != "local":
            contract = source_for({"id": name, "source": action.get("contract")}, ("api",))
            failure = action.get("on_failure")
            if not _text(failure) or failure not in states:
                raise ValueError(f"{name} needs a defined on_failure recovery state")
            edges[origin].add(failure)
        if mode == "write":
            unknown = action.get("on_unknown")
            if (not _text(unknown) or unknown not in states or not _text(action.get("receipt"))
                or not _text(action.get("reconcile_with"))):
                raise ValueError(f"{name} needs a receipt, unknown-result state and read-only reconciliation action")
            reconcile = actions.get(action["reconcile_with"], {})
            if (unknown == target or reconcile.get("from") != unknown or reconcile.get("mode") != "read"
                or reconcile.get("to") != target or reconcile.get("on_failure") != unknown):
                raise ValueError(f"{name}.reconcile_with must read from the pending state, confirm the expected destination, and retain pending on lookup failure")
            edges[origin].add(unknown)
        refs = _refs(action, "requirements", requirements)
        covered.update(refs)
        design = sources[state["source"]]
        for ref in refs:
            req = requirements[ref]
            prd = sources[req["source"]]
            matrix.append({
                "acceptance": ref, "state": origin, "action": name, "prd": [prd["locator"], prd["revision"]],
                "design": [design["locator"], design["revision"]], "components": state["components"],
                "native_control": components[control]["native"], "adaptation": components[control]["adaptation"],
                "trigger": action["trigger"], "precondition": action["precondition"], "mode": mode,
                "contract": [contract["locator"], contract["revision"]] if contract else None,
                "receipt": action.get("receipt"), "to": target, "on_failure": action.get("on_failure"),
                "on_unknown": action.get("on_unknown"), "reconcile_with": action.get("reconcile_with"),
                "platform_check": action["platform_check"], "checkpoint": req["checkpoint"],
            })

    if covered != set(requirements):
        raise ValueError("requirements missing an action: " + ", ".join(sorted(set(requirements) - covered)))
    reached, pending = set(), [spec["entry_state"]]
    while pending:
        current = pending.pop()
        if current not in reached:
            reached.add(current)
            pending.extend(edges[current] - reached)
    if reached != set(states):
        raise ValueError("states unreachable from entry: " + ", ".join(sorted(set(states) - reached)))

    # HTML is optional. When supplied the caller pairs this fragment with its exact design source.
    for source in sources.values():
        if "html" not in source:
            continue
        if source["kind"] != "demo" or not _text(source["html"]):
            raise ValueError(f"{source['id']}.html requires a nonempty demo fragment")
        parser = _Markers()
        try:
            parser.feed(source["html"])
            parser.close()
        except (ValueError, AssertionError, NotImplementedError) as error:
            raise ValueError(f"{source['id']} contains invalid storyboard markup") from error
        related = [s for s in states.values() if s["source"] == source["id"]]
        ids = {s["id"] for s in related}
        controls = {(s["id"], c) for s in related for c in s["components"]}
        markers = {(a["from"], a["component"], a["id"]) for a in actions.values() if a["from"] in ids}
        for key, actual, expected in (("state", parser.states, ids), ("component", parser.components, controls),
                                      ("action", parser.actions, markers)):
            if actual != expected:
                raise ValueError(f"{source['id']} data-{key} markers differ from the handoff: " +
                                 ", ".join(sorted(map(repr, actual ^ expected))))
    for check in matrix:
        encoded = json.dumps(check, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        check["check_sha256"] = hashlib.sha256(encoded).hexdigest()
    return matrix


def run(data: dict) -> dict:
    spec = data.get("ui_handoff") if isinstance(data, dict) else None
    try:
        if not isinstance(spec, dict):
            raise ValueError("provide ui_handoff as an object")
        matrix = _matrix(spec)
    except ValueError as error:
        return {"status": "blocked", "findings": [str(error)], "matrix": []}
    findings = []
    if "receipts" in spec:
        receipts = spec["receipts"]
        if not isinstance(receipts, list):
            findings.append("receipts must be an array")
        else:
            expected = {(r["action"], r["acceptance"]): r for r in matrix}
            for row in receipts:
                if not isinstance(row, dict) or not all(_text(row.get(k)) for k in ("action", "acceptance")):
                    findings.append("receipt is missing its action or acceptance ID")
                    continue
                pair = (row["action"], row["acceptance"])
                check = expected.pop(pair, None)
                if not check:
                    findings.append(f"unknown or duplicate receipt {pair}")
                elif (row.get("baseline") != spec["baseline"] or row.get("platform") != spec["platform"]
                      or row.get("check_sha256") != check["check_sha256"] or row.get("checkpoint") != check["checkpoint"] or row.get("passed") is not True
                      or not all(_text(row.get(k)) for k in ("run_id", "evidence", "observed"))):
                    findings.append(f"{pair}: need a passing target run with matching revision and recorded observation")
            if expected:
                findings.append("missing target receipts: " + ", ".join(f"{a}/{r}" for a, r in sorted(expected)))
    status = "blocked" if findings else ("passed" if "receipts" in spec else "planned")
    return {"status": status, "findings": findings, "matrix": matrix}
