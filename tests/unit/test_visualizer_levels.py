"""Every built-in recipe output has a diagram level."""

from self_replicating_factory_sim import RECIPES
from visualize_factory_system import resource_levels


def test_every_recipe_output_has_a_level():
    missing = [recipe.output for recipe in RECIPES if recipe.output not in resource_levels]
    assert missing == []
