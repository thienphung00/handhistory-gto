from __future__ import annotations

import os
import re
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from solver_adapter.errors import SolverAdapterError

_DEFAULT_SOLVER_TIMEOUT_S = 3600.0


def _solver_adapter_repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def bundled_console_solver() -> Path:
    """Vendored macOS CLI binary shipped under ``external_solver/`` (if present)."""
    return (
        _solver_adapter_repo_root()
        / "external_solver"
        / "TexasSolver-master"
        / "TexasSolver-v0.2.0-MacOs"
        / "console_solver"
    )


def resolve_texassolver_bin(*, explicit: Path | None = None) -> Path:
    """
    Pick TexasSolver ``console_solver`` CLI path:

    1. ``explicit`` kwarg when provided and refers to an existing file
    2. ``TEXASSOLVER_BIN`` when set and the path exists
    3. ``TEXASSOLVER_VER_BIN`` (legacy / typo alias) when set and the path exists
    4. bundled ``TexasSolver-v0.2.0-MacOs/console_solver`` inside this repo when present
    """
    if explicit is not None:
        ep = explicit.expanduser().resolve(strict=False)
        if ep.is_file():
            return ep
        raise FileNotFoundError(
            f"TexasSolver explicit bin_path is not a file: {explicit} "
            f"(resolved {ep}). Expected the `console_solver` CLI executable."
        )
    for env_key in ("TEXASSOLVER_BIN", "TEXASSOLVER_VER_BIN"):
        raw = os.environ.get(env_key, "").strip()
        if raw:
            p = Path(raw).expanduser().resolve(strict=False)
            if p.is_file():
                return p

    disable_bundle = os.environ.get("DISABLE_BUNDLED_TEXASSOLVER", "").strip().lower() in (
        "1",
        "true",
        "yes",
    )
    if not disable_bundle:
        cand = bundled_console_solver().resolve(strict=False)
        if cand.is_file():
            return cand

    raise RuntimeError(
        "TexasSolver binary not found. Set TEXASSOLVER_BIN (or TEXASSOLVER_VER_BIN) to the "
        f"full path of `console_solver`, or keep the vendored build at {bundled_console_solver()}. "
        "Tests may set DISABLE_BUNDLED_TEXASSOLVER=1 to force resolver errors when no BIN is configured."
    )


def resolve_texassolver_timeout_s(explicit: float | None = None) -> float | None:
    """
    Seconds for TexasSolver subprocess.run(timeout=...), or None for no limit.

    If explicit is not None: values <= 0 mean unlimited (None); otherwise use explicit.
    If explicit is None: read SOLVER_ADAPTER_TIMEOUT_S; empty unset uses default
    (_DEFAULT_SOLVER_TIMEOUT_S). Env may be 0, none, or unlimited for no limit.
    """
    if explicit is not None:
        return None if explicit <= 0 else float(explicit)
    raw = os.environ.get("SOLVER_ADAPTER_TIMEOUT_S", "").strip()
    if not raw:
        return _DEFAULT_SOLVER_TIMEOUT_S
    low = raw.lower()
    if low in ("none", "unlimited") or raw == "0":
        return None
    return float(raw)


def default_resource_dir(bin_path: Path) -> Path:
    """
    Best-effort resources/ next to common TexasSolver layouts.
    """
    p = bin_path.resolve()
    cand = p.parent / "resources"
    if cand.is_dir():
        return cand
    cand2 = p.parent.parent / "resources"
    if cand2.is_dir():
        return cand2
    return cand


def run_texassolver_script(
    *,
    script_body: str,
    bin_path: Path | None = None,
    resource_dir: Path | None = None,
    cwd: Path | None = None,
    timeout_s: float | None = None,
    hand_id: str | None = None,
) -> None:
    """
    Run TexasSolver console with a script file. Requires TEXASSOLVER_BIN unless bin_path set.

    timeout_s: None means use resolve_texassolver_timeout_s (env / default). Pass <= 0 for no limit.
    """
    bp = resolve_texassolver_bin(explicit=bin_path)

    rd = resource_dir
    if rd is None:
        env_rd = os.environ.get("TEXASSOLVER_RESOURCE_DIR", "").strip()
        rd = Path(env_rd) if env_rd else default_resource_dir(bp)
    if not rd.is_dir():
        raise FileNotFoundError(f"TexasSolver resources dir not found: {rd}")

    work = cwd or Path(tempfile.mkdtemp(prefix="texassolver_run_"))
    work.mkdir(parents=True, exist_ok=True)
    script_path = work / "run_commands.txt"
    script_path.write_text(script_body, encoding="utf-8")

    cmd = [str(bp), "-i", str(script_path), "-r", str(rd), "-m", "holdem"]
    t = resolve_texassolver_timeout_s(timeout_s)

    # Best-effort extraction from the script for nicer logs (no need to plumb more args).
    max_iter: int | None = None
    print_interval: int | None = None
    for line in script_body.splitlines():
        if max_iter is None:
            m = re.match(r"^\s*set_max_iteration\s+(?P<n>\d+)\s*$", line)
            if m:
                max_iter = int(m.group("n"))
                continue
        if print_interval is None:
            m = re.match(r"^\s*set_print_interval\s+(?P<n>\d+)\s*$", line)
            if m:
                print_interval = int(m.group("n"))
                continue
        if max_iter is not None and print_interval is not None:
            break

    prefix = f"[solver{f' hand_id={hand_id}' if hand_id else ''}]"
    if max_iter is not None:
        print(f"{prefix} start max_iter={max_iter} print_interval={print_interval or 'unknown'} cwd={work}")
    else:
        print(f"{prefix} start cwd={work}")

    # Stream solver stdout live so users can see progress. We also derive a stable “every 10 iters”
    # log line from TexasSolver's own `Iter:` / `time used:` output.
    last_iter: int | None = None
    last_time_used: float | None = None
    pending_iter: int | None = None
    t0 = time.time()

    try:
        with subprocess.Popen(
            cmd,
            cwd=str(work),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        ) as proc:
            assert proc.stdout is not None
            for raw in iter(proc.stdout.readline, ""):
                # Always forward solver output.
                print(raw, end="")

                s = raw.strip()
                m_it = re.match(r"^Iter:\s*(?P<n>-?\d+)\s*$", s)
                if m_it:
                    try:
                        pending_iter = int(m_it.group("n"))
                    except Exception:
                        pending_iter = None
                    continue

                m_t = re.match(r"^time used:\s*(?P<t>[0-9]*\.?[0-9]+)\s*$", s)
                if m_t:
                    try:
                        t_used = float(m_t.group("t"))
                    except Exception:
                        t_used = None

                    if pending_iter is not None and t_used is not None:
                        dt = (
                            (t_used - last_time_used)
                            if last_time_used is not None
                            else t_used
                        )
                        d_iter = (
                            (pending_iter - last_iter)
                            if last_iter is not None
                            else None
                        )
                        if d_iter is None:
                            print(f"{prefix} progress iter={pending_iter} dt={dt:.3f}s total={t_used:.3f}s")
                        else:
                            print(
                                f"{prefix} progress iter={pending_iter} (+{d_iter}) "
                                f"dt={dt:.3f}s total={t_used:.3f}s"
                            )
                        last_iter = pending_iter
                        last_time_used = t_used
                    continue

            rc = proc.wait(timeout=t)
            if rc == 0:
                return
            if rc < 0:
                sig = -int(rc)
                try:
                    sig_name = signal.Signals(sig).name
                except ValueError:
                    sig_name = f"SIGNAL_{sig}"
                extra = ""
                if sig == signal.SIGKILL:
                    extra = (
                        " On macOS/Linux this usually means the OS killed the process for using too much "
                        "memory. Close other heavy apps, run cache precompute with fewer solver threads "
                        "(e.g. --threads 1), or avoid solving the largest postflop trees in one batch."
                    )
                elif sig == signal.SIGABRT:
                    extra = (
                        " The native solver aborted (often transient under memory pressure or after a long "
                        "batch with --threads 8). Re-run this hand; if it persists, retry with --threads 2 "
                        "or --threads 1."
                    )
                raise SolverAdapterError(f"TexasSolver stopped: {sig_name} ({sig}).{extra}")
            raise subprocess.CalledProcessError(rc, cmd)
    except subprocess.TimeoutExpired:
        # Add a tiny bit more context for the user; preserve the actual exception type.
        ran_s = time.time() - t0
        print(f"{prefix} TIMEOUT after {ran_s:.1f}s (limit={t})")
        raise
