"""Read project-owned evidence referenced by the two UI acceptance skills."""

import hashlib
import json
from pathlib import Path
import re
import stat


def label(value):
    return isinstance(value, str) and bool(value.strip())


def sha256_id(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def plan_hash(contract, skill):
    encoded = json.dumps([skill, 1, contract], ensure_ascii=True, sort_keys=True,
                         separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("ascii")).hexdigest()


def _json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate field: " + key)
        result[key] = value
    return result


def verify_file(ref, *, read_json=False):
    """Verify a file relative to the invocation directory. Parse the same bytes when requested."""
    if not isinstance(ref, dict) or not sha256_id(ref.get("sha256")):
        raise ValueError("supply a relative path and a lowercase SHA-256")
    name = ref.get("path")
    if not label(name) or "\\" in name or "\x00" in name or ":" in name:
        raise ValueError("use a portable relative evidence path")
    if any(part in ("", ".", "..") for part in name.split("/")):
        raise ValueError("evidence path must stay within the invocation directory")
    root = Path.cwd().resolve()
    try:
        path = (root / name).resolve(strict=True)
        path.relative_to(root)
        if not stat.S_ISREG(path.stat().st_mode):
            raise ValueError("evidence must be a regular file")
        digest = hashlib.sha256()
        payload = bytearray()
        total = 0
        with path.open("rb") as handle:
            while True:
                chunk = handle.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if read_json:
                    if total > 8 * 1024 * 1024:
                        raise ValueError("normalized report exceeds 8 MiB")
                    payload.extend(chunk)
                digest.update(chunk)
    except (OSError, RuntimeError, ValueError) as exc:
        raise ValueError("cannot read this project evidence file: " + name) from exc
    if not total or digest.hexdigest() != ref["sha256"]:
        raise ValueError("empty evidence or SHA-256 mismatch: " + name)
    if not read_json:
        return path
    try:
        report = json.loads(payload.decode("utf-8"), object_pairs_hook=_json_object)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ValueError("normalized report must contain UTF-8 JSON") from exc
    if not isinstance(report, dict):
        raise ValueError("normalized report must be a JSON object")
    return path, report
