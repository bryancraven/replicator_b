"""Modular factory can tick without calling missing methods."""

from modular_factory_adapter import ModularFactory
from modular_framework import UpdateStrategy


def test_short_modular_run_does_not_crash(capsys):
    factory = ModularFactory({"initial_solar_capacity_kw": 50})
    result = factory.run_simulation(max_hours=0.2, time_step=0.1)
    captured = capsys.readouterr()
    assert "simulation_time" in result
    assert "ULTRA-REALISTIC REPLICATION" not in captured.out
    assert factory.orchestrator is not None
    factory.set_update_strategy(UpdateStrategy.SEQUENTIAL)
