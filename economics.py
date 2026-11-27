"""Price a recipe from a caller-supplied rate table."""

from typing import Dict


def price_recipe(
    inputs: Dict[str, float],
    prices: Dict[str, float],
    energy_kwh: float = 0,
    energy_price: float = 0,
) -> float:
    total = 0.0
    for name, quantity in inputs.items():
        total += float(quantity) * float(prices[name])
    total += float(energy_kwh) * float(energy_price)
    return total
