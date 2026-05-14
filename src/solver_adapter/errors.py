from __future__ import annotations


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
