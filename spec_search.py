"""Bounded search over one field of a spec dict."""

from typing import Any, Callable, Dict, List


def search_spec(base: Dict[str, Any], field: str, candidates: List[Any], score_fn: Callable[[Dict[str, Any]], float]) -> Dict[str, Any]:
    """Return the candidate with the lowest score. Does not run a simulation."""
    best = None
    best_score = None
    for value in candidates:
        trial = dict(base)
        trial[field] = value
        score = score_fn(trial)
        if best_score is None or score < best_score:
            best = trial
            best_score = score
    if best is None:
        return dict(base)
    return best
