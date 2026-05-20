from __future__ import annotations

from typing import Any


class SolverAdapterError(Exception):
    pass


class InvalidScenarioError(SolverAdapterError):
    pass


class UnsupportedRangeSpotError(SolverAdapterError):
    pass


class InvalidSolverOutputError(SolverAdapterError):
    pass


class InvalidSolverMatricesError(InvalidSolverOutputError):
    """Solver JSON has combo-level probabilities but mismatched/missing combo EV matrices."""


class SpotPreflightSkippedError(SolverAdapterError):
    """Scenario skipped before invoking TexasSolver (guard rails)."""

    def __init__(self, message: str, *, metrics: dict[str, Any], reason: str) -> None:
        super().__init__(message)
        self.metrics = metrics
        self.reason = reason
