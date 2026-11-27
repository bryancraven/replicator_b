#!/usr/bin/env python3
"""Registry side effects from importing factory_builder."""

import factory_builder
from modular_framework import SubsystemRegistry


def test_custom_subsystems_registered_on_factory_builder_import():
    """Importing factory_builder registers custom subsystem implementations."""
    available = SubsystemRegistry.list_available()
    for name in (
        "genetic_routing",
        "predictive_maintenance",
        "spc_quality",
        "renewable_optimizer",
    ):
        assert name in available


def test_genetic_optimized_spec_subsystems_validate():
    """genetic_optimized.json names implementations that the registry provides."""
    assert factory_builder.validate_spec_subsystems("specs/genetic_optimized.json") is True
