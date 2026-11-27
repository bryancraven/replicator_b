"""factory_builder registers the custom subsystem names."""

import factory_builder
from modular_framework import SubsystemRegistry


def test_custom_subsystems_registered_on_import():
    available = SubsystemRegistry.list_available()
    for name in ("genetic_routing", "predictive_maintenance", "spc_quality", "renewable_optimizer"):
        assert name in available


def test_genetic_spec_subsystems_validate():
    assert factory_builder.validate_spec_subsystems("specs/genetic_optimized.json") is True
