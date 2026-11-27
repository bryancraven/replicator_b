"""The built-in recipe list still has the gaps the assessment describes."""

from self_replicating_factory_sim import RECIPES, ResourceType


def test_consumed_resources_without_recipes():
    outputs = {recipe.output for recipe in RECIPES}
    missing = set()
    for recipe in RECIPES:
        for name in recipe.inputs:
            if name not in outputs:
                missing.add(name)
    assert ResourceType.MICROPROCESSOR in missing
    assert ResourceType.MEMORY_CHIP in missing
    assert ResourceType.POWER_REGULATOR in missing
    assert ResourceType.BATTERY_CELL in missing
    assert ResourceType.CONVEYOR_SYSTEM in missing
