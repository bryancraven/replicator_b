"""Layout search stays at least as short as the plain grid."""

from layout_search import grid_positions, manhattan_traffic, search_layout


def test_search_is_no_worse_than_the_grid():
    names = ["a", "b", "c", "d"]
    flows = [("a", "d", 5.0), ("b", "c", 1.0)]
    chosen = search_layout(names, flows)
    grid = grid_positions(names)
    assert manhattan_traffic(chosen, flows) <= manhattan_traffic(grid, flows)
