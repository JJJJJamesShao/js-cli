"""Validate the ownership and dependency graph of a proposed module plan."""

from graphlib import CycleError, TopologicalSorter
import re
import unicodedata


MODULE_ID = re.compile(r"[a-z][a-z0-9-]{0,39}")
LAYERS = {"foundation": 0, "shared": 1, "domain": 2}


def _valid_id(value):
    return isinstance(value, str) and MODULE_ID.fullmatch(value) is not None


def _path_key(path):
    if not isinstance(path, str) or not path.strip():
        return None
    if any(char in path for char in "\\:*?[]") or any(ord(char) < 32 for char in path):
        return None
    parts = tuple(unicodedata.normalize("NFC", part.casefold()) for part in path.split("/"))
    if any(part in ("", ".", "..", ".git", ".gitmodules") for part in parts):
        return None
    return parts


def _files(module, location, owners, report):
    files = module.get("files")
    if not isinstance(files, list) or not files:
        report("missing_files", location + ".files", "Declare a nonempty list of owned file paths.")
        return
    for index, path in enumerate(files):
        at = f"{location}.files[{index}]"
        key = _path_key(path)
        if key is None:
            report("invalid_path", at, "Use an exact repository-relative file path with '/' separators.")
        elif key in owners:
            owner, first = owners[key]
            report("duplicate_owner", at, f"This path is already claimed by '{owner}' at {first}.")
        else:
            owners[key] = module["id"], at


def _dependencies(module, location, report):
    values = module.get("depends_on")
    result = {}
    if not isinstance(values, list):
        report("invalid_dependencies", location + ".depends_on", "Declare dependencies as an array of module IDs, using [] for none.")
        return result
    for index, value in enumerate(values):
        at = f"{location}.depends_on[{index}]"
        if not _valid_id(value):
            report("invalid_dependency", at, "Use a valid module ID in the dependency list.")
        elif value == module["id"]:
            report("self_dependency", at, f"Remove the dependency of '{value}' on itself.")
        elif value in result:
            report("duplicate_dependency", at, f"'{value}' is already listed at {result[value]}.")
        else:
            result[value] = at
    return result


def run(data: dict) -> dict:
    """Return blocking findings or parallelizable waves. No files are opened."""
    findings = []
    owners = {}
    graph = {}
    layers = {}

    def report(code, location, message):
        findings.append({"code": code, "location": location, "message": message})

    modules = data.get("modules") if isinstance(data, dict) else None
    if not isinstance(modules, list) or not modules:
        report("invalid_modules", "modules", "Provide a nonempty array of modules.")
        return {"status": "blocked", "findings": findings, "waves": []}

    for index, module in enumerate(modules):
        location = f"modules[{index}]"
        if not isinstance(module, dict) or not _valid_id(module.get("id")):
            report("invalid_module", location, "Each module needs an ID matching [a-z][a-z0-9-]{0,39}.")
            continue
        name = module["id"]
        if name in graph:
            report("duplicate_module", location + ".id", f"Use distinct IDs. '{name}' appeared earlier.")
            continue
        if "layer" in module:
            layer = module["layer"]
            if isinstance(layer, str) and layer in LAYERS:
                layers[name] = LAYERS[layer]
            else:
                report("invalid_layer", location + ".layer", "Use foundation, shared, or domain.")
        if "contract" in module and (not isinstance(module["contract"], str) or not module["contract"].strip()):
            report("invalid_contract", location + ".contract", "Describe the module's observable contract.")
        _files(module, location, owners, report)
        graph[name] = _dependencies(module, location, report)

    for path, (_, at) in owners.items():
        for depth in range(1, len(path)):
            parent = path[:depth]
            if parent in owners:
                owner, first = owners[parent]
                report("overlapping_paths", at, f"Parent path '{'/'.join(parent)}' is declared as a file by '{owner}' at {first}.")
                break

    order = TopologicalSorter()
    for name, dependencies in graph.items():
        known = []
        for dep, at in dependencies.items():
            if dep not in graph:
                report("unknown_dependency", at, f"Declare module '{dep}' or correct this reference.")
                continue
            if name in layers and dep in layers and layers[dep] > layers[name]:
                report("layer_violation", at, f"'{name}' cannot depend on the higher layer of '{dep}'.")
            known.append(dep)
        order.add(name, *known)
    waves = []
    try:
        order.prepare()
    except CycleError as error:
        report("dependency_cycle", "modules", "Break the dependency cycle: " + " -> ".join(error.args[1]))
    if findings:
        return {"status": "blocked", "findings": findings, "waves": []}
    while order.is_active():
        ready = sorted(order.get_ready())
        waves.append(ready)
        order.done(*ready)
    return {"status": "passed", "findings": [], "waves": waves}
