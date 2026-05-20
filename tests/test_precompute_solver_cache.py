from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from solver_adapter.errors import SolverAdapterError, SpotPreflightSkippedError


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _load_precompute_module():
    path = _repo_root() / "scripts" / "precompute_solver_cache.py"
    name = "precompute_solver_cache_test"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _minimal_flop_hand(hand_id: str) -> dict:
    return {
        "id": hand_id,
        "hh": "9c9h",
        "s": 33,
        "pos": "UTGvsBB",
        "hero_seat": "UTG",
        "villain_seat": "BB",
        "pf": "R2_C",
        "pf-aggressor": "UTG",
        "fl": {"bd": "4sAcQc", "p": 5, "ln": "X_B33_F"},
    }


def test_run_precompute_continues_after_solver_error(tmp_path: Path) -> None:
    prec = _load_precompute_module()
    rr = _repo_root() / "data" / "ranges" / "8max_range"
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    ledger = tmp_path / "ledger.jsonl"
    compact = tmp_path / "batch.json"
    compact.write_text(
        json.dumps(
            {
                "hands": [
                    _minimal_flop_hand("HAND_FAIL"),
                    _minimal_flop_hand("HAND_OK"),
                ]
            }
        ),
        encoding="utf-8",
    )

    calls: list[str] = []

    def fake_solve(hand, **kwargs):
        hid = str(hand.get("id"))
        calls.append(hid)
        if hid == "HAND_FAIL":
            raise SolverAdapterError("simulated solver failure")
        return {"solve": {"cache_hit": False}}

    cfg = prec.PrecomputeConfig(
        ranges_root=rr,
        cache_dir=cache_dir,
        gto_out_dir=None,
        iterations=1,
        accuracy=0.5,
        threads=1,
        isomorphism=1,
        solver_timeout_s=None,
        max_hands=0,
        resume_after_hand_id=None,
        failure_ledger=ledger,
        preflight_log=False,
        preflight_max_board_cards=None,
        preflight_max_eff_stack_bb=None,
        preflight_max_total_action_tokens=None,
    )

    with patch.object(prec, "solve_compact_hand", side_effect=fake_solve):
        stats = prec.run_precompute([compact], cfg, 0.0, print_fn=lambda *_a, **_k: None)

    assert calls == ["HAND_FAIL", "HAND_OK"]
    assert stats.total == 2
    assert stats.failed == 1
    assert stats.solved == 1
    lines = ledger.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    row = json.loads(lines[0])
    assert row["status"] == "failed"
    assert row["hand_id"] == "HAND_FAIL"


def test_run_precompute_retries_once_on_sigabrt(tmp_path: Path) -> None:
    prec = _load_precompute_module()
    rr = _repo_root() / "data" / "ranges" / "8max_range"
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    compact = tmp_path / "batch.json"
    compact.write_text(
        json.dumps({"hands": [_minimal_flop_hand("HAND_RETRY")]}),
        encoding="utf-8",
    )
    calls: list[str] = []

    def fake_solve(hand, **kwargs):
        calls.append(str(hand.get("id")))
        if len(calls) == 1:
            raise SolverAdapterError("TexasSolver stopped: SIGABRT (6).")
        return {"solve": {"cache_hit": False}}

    cfg = prec.PrecomputeConfig(
        ranges_root=rr,
        cache_dir=cache_dir,
        gto_out_dir=None,
        iterations=1,
        accuracy=0.5,
        threads=1,
        isomorphism=1,
        solver_timeout_s=None,
        max_hands=0,
        resume_after_hand_id=None,
        failure_ledger=None,
        preflight_log=False,
        preflight_max_board_cards=None,
        preflight_max_eff_stack_bb=None,
        preflight_max_total_action_tokens=None,
    )

    with patch.object(prec, "solve_compact_hand", side_effect=fake_solve):
        with patch.object(prec.time, "sleep"):
            stats = prec.run_precompute([compact], cfg, 0.0, print_fn=lambda *_a, **_k: None)

    assert calls == ["HAND_RETRY", "HAND_RETRY"]
    assert stats.total == 1
    assert stats.solved == 1
    assert stats.failed == 0


def test_solve_compact_hand_preflight_skip_before_solver() -> None:
    from solver_adapter.api import solve_compact_hand

    rr = _repo_root() / "data" / "ranges" / "8max_range"
    river = {
        "id": "RIVER_ONLY",
        "hh": "AcKc",
        "s": 8,
        "pos": "COvsBB",
        "hero_seat": "BB",
        "villain_seat": "CO",
        "pf": "R8_R20_C",
        "pf-aggressor": "BB",
        "fl": {"bd": "4d3d2sJcQs", "p": 36, "ln": "", "tln": "", "rln": ""},
    }
    with pytest.raises(SpotPreflightSkippedError):
        solve_compact_hand(
            river,
            ranges_root=rr,
            cache_dir=None,
            preflight_max_board_cards=4,
            preflight_log=False,
        )
