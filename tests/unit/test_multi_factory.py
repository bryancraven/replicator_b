"""Two factories can exchange one shipment."""

from self_replicating_factory_sim import CONFIG, Factory, ResourceType
from multi_factory import transfer


def test_transfer_moves_stock():
    config = dict(CONFIG)
    config["enable_degradation"] = False
    source = Factory(config)
    dest = Factory(config)
    source.storage.current_inventory[ResourceType.STEEL] = 8
    moved = transfer(source, dest, ResourceType.STEEL, 5)
    assert moved == 5
    assert source.storage.current_inventory[ResourceType.STEEL] == 3
    assert dest.storage.current_inventory[ResourceType.STEEL] == 5
