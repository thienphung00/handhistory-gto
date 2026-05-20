from __future__ import annotations

import math
from typing import Any, Mapping

from solver_adapter.errors import InvalidSolverMatricesError, InvalidSolverOutputError
from solver_adapter.solve_cache import CACHE_SCHEMA_VERSION, CACHE_SCHEMA_VERSION_LEGACY


_EXPORT_FULL_STRATEGY_DEFAULT = True


def required_dealcards_depth(board: str) -> int:
    """
    Minimum ``dealcards`` chance nodes required for a compact board string.

    Minimum ``dealcards`` nodes for traversal to turn / river decision points.

    ``set_board`` is flop-only; turn and river cards appear under ``dealcards``.
    """
    n = len(board)
    if n == 6:
        return 0
    if n == 8:
        return 1
    if n == 10:
        return 2
    raise ValueError(f"Unexpected board length: {n}")


def count_dealcards_nodes(root: Mapping[str, Any]) -> int:
    """Count nodes that expose a ``dealcards`` map (street-ending chance nodes)."""
    n = 0

    def walk(node: Any) -> None:
        nonlocal n
        if not isinstance(node, dict):
            return
        if "dealcards" in node:
            n += 1
        ch = node.get("childrens")
        if isinstance(ch, dict):
            for child in ch.values():
                walk(child)
        dc = node.get("dealcards")
        if isinstance(dc, dict):
            for child in dc.values():
                walk(child)

    walk(root)
    return n


def export_has_required_dealcards_depth(root: Mapping[str, Any], board: str) -> bool:
    """True when the export contains enough ``dealcards`` nodes for ``board``."""
    return count_dealcards_nodes(root) >= required_dealcards_depth(board)


def assert_export_has_required_dealcards_depth(root: Mapping[str, Any], board: str) -> None:
    """Raise when the export lacks required ``dealcards`` depth for ``board``."""
    required = required_dealcards_depth(board)
    actual = count_dealcards_nodes(root)
    if actual < required:
        raise InvalidSolverOutputError(
            f"Expected at least {required} dealcards nodes, found {actual}"
        )


def export_full_strategy_matrices_enabled() -> bool:
    """When False, callers may omit full-matrix validation (reserved for future use)."""
    return _EXPORT_FULL_STRATEGY_DEFAULT


def _looks_like_combo_ev_rows_table(d: Mapping[str, Any]) -> bool:
    """True when ``d`` maps combo strings to same-length numeric rows (solver ``strategy.evs`` shape)."""

    if not isinstance(d, dict) or not d:
        return False
    for k, v in d.items():
        if not isinstance(k, str):
            return False
        if not isinstance(v, list) or not v:
            return False
        if not all(isinstance(x, (int, float)) for x in v):
            return False
    return True


def _normalize_misnested_strategy_evs_inplace(node: Any) -> None:
    """
    Repair exports that placed ``evs`` under ``strategy.strategy`` (next to combo keys).

    Without this fix, validators either treat ``\"evs\"`` as a spurious pseudo-combo row or classify
    the tree inconsistently versus nodes that expose ``strategy.evs`` at the canonical level.

    Harmless no-op when the inner ``evs`` block is absent or malformed.
    """

    if not isinstance(node, dict):
        return
    st = node.get("strategy")
    if isinstance(st, dict):
        mat = st.get("strategy")
        if isinstance(mat, dict) and "evs" in mat:
            nested = mat.get("evs")
            if isinstance(nested, dict) and nested and _looks_like_combo_ev_rows_table(nested):
                top = st.get("evs")
                top_nonempty = isinstance(top, dict) and bool(top)
                if not top_nonempty:
                    st["evs"] = dict(nested)
                mat.pop("evs", None)
    ch = node.get("childrens")
    if isinstance(ch, dict):
        for child in ch.values():
            _normalize_misnested_strategy_evs_inplace(child)
    dc = node.get("dealcards")
    if isinstance(dc, dict):
        for child in dc.values():
            _normalize_misnested_strategy_evs_inplace(child)


def validate_solver_export_for_cache(root: Mapping[str, Any]) -> int:
    """
    Validate solver JSON and classify cache schema:

    - **v1** (`CACHE_SCHEMA_VERSION_LEGACY`): combo ``strategy.strategy`` present but TexasSolver did not
      emit matching ``strategy.evs`` (stock ``console_solver`` builds).
    - **v2** (`CACHE_SCHEMA_VERSION`): every non-empty combo strategy block has matching finite ``strategy.evs``.

    When some decision nodes expose combo EV rows and others do not (partial / fork binaries), classify as
    **v1**: strategy matrices must still validate; downstream treats EV-derived metrics as unavailable on
    the sparse subsets.

    Returns the schema integer to persist. Raises on corrupt exports after normalization.

    Intended for payloads about to be written to the solve cache.
    """
    if not export_full_strategy_matrices_enabled():
        return CACHE_SCHEMA_VERSION_LEGACY
    if not isinstance(root, dict):
        raise InvalidSolverMatricesError("solver root must be a JSON object")

    _normalize_misnested_strategy_evs_inplace(root)

    matrix_nodes: list[tuple[str, Mapping[str, Any]]] = []

    def walk(node: Any, path: str) -> None:
        if not isinstance(node, dict):
            return
        st = node.get("strategy")
        if isinstance(st, dict):
            mat = st.get("strategy")
            if isinstance(mat, dict) and mat:
                matrix_nodes.append((path, node))
        ch = node.get("childrens")
        if isinstance(ch, dict):
            for k, child in ch.items():
                walk(child, f"{path}/childrens/{k}")
        dc = node.get("dealcards")
        if isinstance(dc, dict):
            for k, child in dc.items():
                walk(child, f"{path}/dealcards/{k}")

    walk(root, "root")

    if not matrix_nodes:
        return CACHE_SCHEMA_VERSION_LEGACY

    with_evs: list[tuple[str, Mapping[str, Any]]] = []
    without_evs: list[tuple[str, Mapping[str, Any]]] = []
    for path, node in matrix_nodes:
        st = node.get("strategy")
        assert isinstance(st, dict)
        evs = st.get("evs")
        if isinstance(evs, dict) and evs:
            with_evs.append((path, node))
        else:
            without_evs.append((path, node))

    if with_evs and without_evs:
        for path, node in matrix_nodes:
            _validate_strategy_matrix_only(node, path=path)
        return CACHE_SCHEMA_VERSION_LEGACY

    if without_evs:
        for path, node in without_evs:
            _validate_strategy_matrix_only(node, path=path)
        return CACHE_SCHEMA_VERSION_LEGACY

    for path, node in with_evs:
        _validate_full_strategy_and_ev_node(node, path=path)

    return CACHE_SCHEMA_VERSION


def validate_solver_combo_matrices_for_cache(root: Mapping[str, Any]) -> None:
    """
    Strict helper for tests / tooling: require **v2** (combo strategy plus matching combo EV rows).

    Stock TexasSolver binaries fail this intentionally.
    """
    ver = validate_solver_export_for_cache(root)
    if ver != CACHE_SCHEMA_VERSION:
        raise InvalidSolverMatricesError(
            "expected full combo strategy+EV export (cache schema v2). "
            "This binary looks like upstream TexasSolver (strategy without strategy.evs). "
            "Rebuild external_solver/TexasSolver-master with the PCfrSolver JSON export patch, "
            "or tolerate schema v1 via validate_solver_export_for_cache()."
        )


def _validate_strategy_matrix_only(node: Mapping[str, Any], *, path: str) -> None:
    st = node.get("strategy")
    if not isinstance(st, dict):
        return
    mat = st.get("strategy")
    if not isinstance(mat, dict) or not mat:
        return
    actions = node.get("actions")
    if not isinstance(actions, list) or len(actions) == 0:
        raise InvalidSolverMatricesError(f"{path}: actions missing or empty where strategy.strategy is set")
    n_act = len(actions)
    for combo, srow in mat.items():
        if not isinstance(srow, list):
            raise InvalidSolverMatricesError(f"{path}: strategy row for {combo!r} is not a list")
        if len(srow) != n_act:
            raise InvalidSolverMatricesError(
                f"{path}: strategy row length mismatch for {combo!r}: actions={n_act} got {len(srow)}"
            )
        for col, v in enumerate(srow):
            if not isinstance(v, (int, float)):
                raise InvalidSolverMatricesError(
                    f"{path}: non-numeric strategy value at {combo!r}[{col}]"
                )
            if not math.isfinite(float(v)):
                raise InvalidSolverMatricesError(f"{path}: non-finite strategy value at {combo!r}[{col}]")


def _validate_full_strategy_and_ev_node(node: Mapping[str, Any], *, path: str) -> None:
    st = node.get("strategy")
    if not isinstance(st, dict):
        return
    mat = st.get("strategy")
    if not isinstance(mat, dict) or not mat:
        return

    actions = node.get("actions")
    if not isinstance(actions, list) or len(actions) == 0:
        raise InvalidSolverMatricesError(f"{path}: actions missing or empty where strategy.strategy is set")

    evs = st.get("evs")
    if not isinstance(evs, dict) or not evs:
        raise InvalidSolverMatricesError(
            f"{path}: strategy.strategy is non-empty but strategy.evs is missing or empty"
        )

    if set(mat.keys()) != set(evs.keys()):
        raise InvalidSolverMatricesError(
            f"{path}: strategy.strategy keys do not match strategy.evs keys "
            f"(symmetric_diff={set(mat.keys()) ^ set(evs.keys())!r})"
        )

    n_act = len(actions)
    for combo in mat:
        srow = mat.get(combo)
        erow = evs.get(combo)
        if not isinstance(srow, list) or not isinstance(erow, list):
            raise InvalidSolverMatricesError(f"{path}: row for {combo!r} is not a list")
        if len(srow) != n_act or len(erow) != n_act:
            raise InvalidSolverMatricesError(
                f"{path}: row length mismatch for {combo!r}: "
                f"actions={n_act} strategy={len(srow)} evs={len(erow)}"
            )
        for col, v in enumerate(srow):
            if not isinstance(v, (int, float)):
                raise InvalidSolverMatricesError(
                    f"{path}: non-numeric strategy value at {combo!r}[{col}]"
                )
            if not math.isfinite(float(v)):
                raise InvalidSolverMatricesError(f"{path}: non-finite strategy value at {combo!r}[{col}]")
        for col, v in enumerate(erow):
            if v is None:
                continue
            if not isinstance(v, (int, float)):
                raise InvalidSolverMatricesError(
                    f"{path}: non-numeric ev value at {combo!r}[{col}]"
                )
            if not math.isfinite(float(v)):
                raise InvalidSolverMatricesError(f"{path}: non-finite ev value at {combo!r}[{col}]")
