"""Factory checkpoints round-trip and can step."""

from self_replicating_factory_sim import CONFIG, Factory


def test_checkpoint_round_trip_and_step(tmp_path):
    config = dict(CONFIG)
    config["enable_weather"] = False
    config["enable_degradation"] = False
    original = Factory(config)
    original.time = 3.0
    original.energy_system.battery_charge_kwh = 123.0
    original.storage.current_inventory  # touch
    path = tmp_path / "checkpoint.json"
    original.save_checkpoint(str(path))

    restored = Factory(config)
    restored.load_checkpoint(str(path))
    assert restored.time == 3.0
    assert restored.energy_system.battery_charge_kwh == 123.0
    restored.simulate_step(0.1)
    assert restored.time == 3.1
