#!/usr/bin/env python3
"""API tests for dynamic software reliability."""

from dynamic_subsystems import DynamicSoftwareProductionSystem
from self_replicating_factory_sim import ResourceType


def test_calculate_software_reliability_uses_shipped_bug_rate():
    """No bug_rates config: default rates come from the built-in resource enum."""
    system = DynamicSoftwareProductionSystem(resource_enum=ResourceType)

    assert system.calculate_software_reliability(ResourceType.PLC_PROGRAM) == 0.95

    pkg = system.develop_software(ResourceType.PLC_PROGRAM, 10)
    assert system.calculate_software_reliability(ResourceType.PLC_PROGRAM) == 1.0 - pkg["bug_rate"]

    assert ResourceType.STEEL not in system.bug_rates
    assert system.calculate_software_reliability(ResourceType.STEEL) == 1.0
