"""Compare a simple floor grid with an alternate order."""

from typing import Dict, Iterable, List, Sequence, Tuple


Flow = Tuple[str, str, float]


def grid_positions(module_names: Sequence[str]) -> Dict[str, Tuple[float, float]]:
    """Row-major grid with 50 units between neighbors."""
    import math
    names = list(module_names)
    width = max(1, math.ceil(math.sqrt(len(names)))) if names else 1
    positions = {}
    for index, name in enumerate(names):
        positions[name] = (float((index % width) * 50), float((index // width) * 50))
    return positions


def manhattan_traffic(positions: Dict[str, Tuple[float, float]], flows: Iterable[Flow]) -> float:
    total = 0.0
    for source, dest, weight in flows:
        x1, y1 = positions[source]
        x2, y2 = positions[dest]
        total += float(weight) * (abs(x2 - x1) + abs(y2 - y1))
    return total


def search_layout(module_names: List[str], flows: List[Flow]) -> Dict[str, Tuple[float, float]]:
    """Return the grid order or its reverse, whichever has less traffic."""
    forward = grid_positions(module_names)
    reverse = grid_positions(list(reversed(module_names)))
    if manhattan_traffic(reverse, flows) < manhattan_traffic(forward, flows):
        return reverse
    return forward
