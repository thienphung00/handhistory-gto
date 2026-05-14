from __future__ import annotations

import sys
from pathlib import Path


def pytest_configure(config) -> None:
    """
    Ensure `src/` is importable in tests without packaging the project.
    """
    repo_root = Path(__file__).resolve().parents[1]
    src = repo_root / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))
    config.addinivalue_line("markers", "slow: optional integration tests (e.g. live TexasSolver)")

