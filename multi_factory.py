"""Move stock from one Factory to another."""

from typing import Any


def transfer(source: Any, dest: Any, resource: Any, quantity: float) -> float:
    """Move up to `quantity` of `resource` from source storage to dest storage."""
    available = source.storage.current_inventory.get(resource, 0)
    moved = min(float(available), float(quantity))
    if moved <= 0:
        return 0.0
    source.storage.current_inventory[resource] = available - moved
    dest.storage.current_inventory[resource] = dest.storage.current_inventory.get(resource, 0) + moved
    return moved
