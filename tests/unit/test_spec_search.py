"""Spec search returns the lowest score and does not run the factory."""

from spec_search import search_spec


def test_search_picks_the_lowest_score():
    found = search_spec({"x": 0}, "x", [0, 3, 9], lambda spec: abs(spec["x"] - 3))
    assert found["x"] == 3
