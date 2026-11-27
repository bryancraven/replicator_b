"""Every built-in recipe input is itself produced by a recipe."""

from self_replicating_factory_sim import RECIPES


def test_every_recipe_input_has_a_recipe():
    outputs = {recipe.output for recipe in RECIPES}
    missing = []
    for recipe in RECIPES:
        for name in recipe.inputs:
            if name not in outputs:
                missing.append((recipe.output.name, name.name))
    assert missing == []
