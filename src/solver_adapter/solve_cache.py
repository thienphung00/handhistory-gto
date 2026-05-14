from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

_JSON_SUFFIX = ".json"

# v1 = strategy matrices allowed without per-combo EV rows (stock TexasSolver JSON).
# v2 = full combo strategy + matching ``strategy.evs`` (rebuilt console_solver with PCfrSolver export patch).
CACHE_SCHEMA_VERSION_LEGACY = 1
CACHE_SCHEMA_VERSION = 2


def solve_script_cache_key(script_body: str) -> str:
    """
    Deterministic key for an exact logical solve (board, stacks, ranges, tree sizing, knobs).

    The ``dump_result`` output path is ignored so temp directories do not bust the cache.
    """
    norm_lines: list[str] = []
    for line in script_body.splitlines():
        if line.strip().startswith("dump_result "):
            norm_lines.append("dump_result <normalized>")
        else:
            norm_lines.append(line)
    normalized = "\n".join(norm_lines) + ("\n" if script_body.endswith("\n") else "")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def cache_read_result(cache_dir: Path, cache_key: str) -> dict[str, Any] | None:
    path = cache_dir / f"{cache_key}{_JSON_SUFFIX}"
    if not path.is_file():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("cache entry must be a JSON object")
    ver = raw.get("cache_schema_version")
    if ver not in (CACHE_SCHEMA_VERSION_LEGACY, CACHE_SCHEMA_VERSION):
        return None
    return raw


def cache_write_result(
    cache_dir: Path,
    cache_key: str,
    result_json: Mapping[str, Any],
    *,
    schema_version: int = CACHE_SCHEMA_VERSION,
) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{cache_key}{_JSON_SUFFIX}"
    merged: dict[str, Any] = dict(result_json)
    merged["cache_schema_version"] = int(schema_version)
    text = json.dumps(merged, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    path.write_text(text, encoding="utf-8")
