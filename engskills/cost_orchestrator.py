"""Schedule supplied work contracts against a local capability and resource inventory."""

from graphlib import CycleError, TopologicalSorter
from unicodedata import normalize


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _strings(value):
    return isinstance(value, list) and all(_text(v) for v in value) and len(set(value)) == len(value)


def _integer(value, minimum=0):
    return type(value) is int and value >= minimum


def _index(rows, label):
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{label} must be a nonempty array")
    result = {}
    for row in rows:
        if not isinstance(row, dict) or not _text(row.get("id")) or row["id"] in result:
            raise ValueError(f"{label} must have unique, nonempty IDs")
        result[row["id"]] = row
    return result


def _resource(name):
    parts = normalize("NFC", name.casefold()).split("/")
    if any(p in ("", ".", "..") for p in parts) or any(c in name for c in "*?[]\\"):
        raise ValueError(f"invalid resource {name!r}; use a logical name or relative path")
    return tuple(parts)


def _conflict(left, right):
    for a, writes_a in left:
        for b, writes_b in right:
            common = min(len(a), len(b))
            if (writes_a or writes_b) and a[:common] == b[:common]:
                return True
    return False


def _prepare(spec):
    profiles = _index(spec.get("profiles"), "profiles")
    tasks = _index(spec.get("tasks"), "tasks")
    for name, profile in profiles.items():
        if not _strings(profile.get("skills")) or not _integer(profile.get("unit_cost")):
            raise ValueError(f"profile {name} needs skills and a nonnegative integer unit_cost")
    graph, locks, assignments = {}, {}, {}
    for name, task in tasks.items():
        if not all(_text(task.get(k)) for k in ("outcome", "artifact", "acceptance")):
            raise ValueError(f"{name} needs an outcome, artifact and observable acceptance")
        for key in ("needs", "depends_on", "reads", "writes"):
            if not _strings(task.get(key, [])):
                raise ValueError(f"{name}.{key} must list distinct nonempty strings")
        if not task.get("needs") or not all(_integer(task.get(k), 1) for k in ("duration", "units")):
            raise ValueError(f"{name} needs skills and positive integer duration and units")
        graph[name] = set(task.get("depends_on", []))
        if graph[name] - tasks.keys():
            raise ValueError(f"{name} references unknown dependencies")
        if "independent_of" in task:
            other = task["independent_of"]
            if not _text(other) or other not in graph[name]:
                raise ValueError(f"{name}.independent_of must name a direct dependency")
        locks[name] = [(_resource(item), key == "writes")
                       for key in ("reads", "writes") for item in task.get(key, [])]
        qualified = [p for p in profiles.values() if set(task["needs"]) <= set(p["skills"])]
        if not qualified:
            raise ValueError(f"no declared profile covers the required skills for {name}")
        assignments[name] = min(qualified, key=lambda p: (p["unit_cost"], p["id"]))
    try:
        order = tuple(TopologicalSorter(graph).static_order())
    except CycleError as error:
        raise ValueError("dependency cycle: " + " -> ".join(error.args[1])) from error
    return tasks, graph, order, locks, assignments


def _schedule(tasks, graph, order, locks, slots):
    # Longest remaining dependency chain prioritizes ready work under contention.
    lengths = {name: tasks[name]["duration"] for name in tasks}
    for name in reversed(order):
        for parent in graph[name]:
            lengths[parent] = max(lengths[parent], tasks[parent]["duration"] + lengths[name])
    remaining, done, active, schedule = set(tasks), set(), {}, []
    now = 0
    while remaining or active:
        finished = [name for name, end in active.items() if end == now]
        for name in finished:
            del active[name]
            done.add(name)
        candidates = sorted((n for n in remaining if graph[n] <= done), key=lambda n: (-lengths[n], n))
        for name in candidates:
            if len(active) == slots:
                break
            if any(_conflict(locks[name], locks[busy]) for busy in active):
                continue
            end = now + tasks[name]["duration"]
            schedule.append({"task": name, "start": now, "end": end})
            remaining.remove(name)
            active[name] = end
        if active:
            now = min(active.values())
    return schedule


def run(data: dict) -> dict:
    """Plan in integer cost units; optionally reconcile versioned task receipts."""
    spec = data.get("orchestration") if isinstance(data, dict) else None
    try:
        if not isinstance(spec, dict) or not _integer(spec.get("max_parallel"), 1):
            raise ValueError("orchestration.max_parallel must be a positive integer")
        for field in ("budget", "spent", "reserve"):
            if field in spec and not _integer(spec[field]):
                raise ValueError(f"{field} must be a nonnegative integer")
        tasks, graph, order, locks, assignments = _prepare(spec)
    except ValueError as error:
        return {"status": "blocked", "findings": [str(error)], "schedule": []}

    receipts, findings = spec.get("receipts"), []
    costs = {n: p["unit_cost"] * tasks[n]["units"] for n, p in assignments.items()}
    verified = []
    if "receipts" in spec:
        if not isinstance(receipts, dict) or set(receipts) != set(tasks):
            findings.append("receipts must cover precisely the task IDs in this plan")
        else:
            for name in order:
                row, task = receipts[name], tasks[name]
                required = ("worker", "revision", "evidence")
                if (not isinstance(row, dict) or not all(_text(row.get(k)) for k in required)
                    or row.get("artifact") != task["artifact"] or row.get("acceptance") != task["acceptance"]
                    or row.get("passed") is not True or not _integer(row.get("actual_cost"))):
                    findings.append(f"{name}: missing or failing versioned artifact, cost or matching acceptance evidence")
                    continue
                costs[name] = row["actual_cost"]
                parents = graph[name]
                consumed = row.get("input_revisions", {})
                if not parents <= set(verified) or consumed != {p: receipts[p]["revision"] for p in parents}:
                    findings.append(f"{name}: input revisions must match the accepted dependencies")
                    continue
                other = task.get("independent_of")
                if other and row["worker"] == receipts[other]["worker"]:
                    findings.append(f"{name}: independent review needs a different worker from {other}")
                    continue
                verified.append(name)

    total = spec.get("spent", 0) + sum(costs.values()) + spec.get("reserve", 0)
    if "budget" in spec and total > spec["budget"]:
        findings.append(f"budget {spec['budget']} is below the required {total} units including reserve")
    status = "blocked" if findings else ("passed" if receipts is not None else "planned")
    schedule = [] if findings else _schedule(tasks, graph, order, locks, spec["max_parallel"])
    for slot in schedule:
        name = slot["task"]
        slot.update(profile=assignments[name]["id"], estimated_cost=assignments[name]["unit_cost"] * tasks[name]["units"],
                    artifact=tasks[name]["artifact"], outcome=tasks[name]["outcome"],
                    acceptance=tasks[name]["acceptance"], depends_on=sorted(graph[name]))
    return {"status": status, "findings": findings, "schedule": schedule,
            "estimated_duration": max((s["end"] for s in schedule), default=None),
            "cost_with_reserve": total, "accepted_receipts": verified}
