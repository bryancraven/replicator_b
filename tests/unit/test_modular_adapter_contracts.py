#!/usr/bin/env python3
"""Contract tests for modular factory adapter wrappers against real subsystems."""

from modular_framework import (
    ConfigManager,
    Event,
    EventBus,
    EventType,
    SimulationContext,
    SubsystemConfig,
    SubsystemOrchestrator,
)
from modular_factory_adapter import (
    CleanroomWrapper,
    EnergySystemWrapper,
    ModularFactory,
    ModularFactoryBridge,
    SoftwareSystemWrapper,
    ThermalSystemWrapper,
    TransportSystemWrapper,
)
from self_replicating_factory_sim import ResourceType


def _context(time=0.0, delta_time=0.1, modules=None):
    return SimulationContext(
        time=time,
        delta_time=delta_time,
        resources={},
        modules={} if modules is None else modules,
        tasks=[],
    )


class TestTransportSystemWrapper:
    def test_update_returns_active_transports(self):
        wrapper = TransportSystemWrapper()
        wrapper.initialize(SubsystemConfig({}), EventBus())
        result = wrapper.update(0.1, _context())

        assert isinstance(result, dict)
        assert "active_transports" in result

    def test_handle_event_schedules_without_distance(self):
        wrapper = TransportSystemWrapper()
        wrapper.initialize(SubsystemConfig({}), EventBus())
        wrapper.handle_event(Event(
            type=EventType.TRANSPORT_REQUESTED,
            source="test",
            data={
                "from_module": "mining",
                "to_module": "refining",
                "resource": ResourceType.IRON_ORE,
                "quantity": 10,
                "priority": 5,
                "distance": 999,
            },
        ))

        assert len(wrapper.transport_system.transport_queue) == 1
        _priority, _job_id, job = wrapper.transport_system.transport_queue[0]
        assert job.priority == 5
        assert job.resource_type == ResourceType.IRON_ORE


class TestThermalSystemWrapper:
    def test_update_empty_modules_returns_within_limits(self):
        wrapper = ThermalSystemWrapper()
        wrapper.initialize(SubsystemConfig({}), EventBus())
        result = wrapper.update(0.1, _context(modules={}))

        assert isinstance(result, dict)
        assert "within_limits" in result
        assert wrapper.thermal_system.config["factory_area_m2"] == 20000
        assert "ambient_temperature" in wrapper.thermal_system.config


class TestEnergySystemWrapper:
    def test_update_sets_numeric_battery_charge(self):
        wrapper = EnergySystemWrapper()
        wrapper.initialize(SubsystemConfig({}), EventBus())
        wrapper.update(0.1, _context(time=12.0, delta_time=0.1))

        charge = wrapper.metrics["battery_charge"]
        assert isinstance(charge, (int, float))
        assert not isinstance(charge, bool)


class TestSoftwareSystemWrapper:
    def test_reliability_from_bug_rate(self):
        wrapper = SoftwareSystemWrapper()
        wrapper.initialize(SubsystemConfig({}), EventBus())

        # Empty library must not raise.
        wrapper.update(0.1, _context())

        wrapper.software_system.develop_software(ResourceType.PLC_PROGRAM, 1.0)
        wrapper.update(0.1, _context())

        reliability = wrapper.metrics["average_reliability"]
        assert isinstance(reliability, float)
        assert 0.0 <= reliability <= 1.0


class TestCleanroomWrapper:
    def test_update_contamination_uses_activity_and_time(self):
        wrapper = CleanroomWrapper()
        wrapper.initialize(SubsystemConfig({"cleanroom_class": 1000}), EventBus())
        wrapper.create_cleanroom("room_1")
        result = wrapper.update(0.1, _context())

        assert "average_contamination" in result
        assert wrapper.cleanrooms["room_1"].time_since_cleaning == 0.1


class TestModularFactory:
    def test_dict_config_short_run(self):
        config = {
            "initial_solar_capacity_kw": 50,
            "solar_panel_efficiency": 0.2,
            "battery_efficiency": 0.95,
        }
        factory = ModularFactory(config)

        assert isinstance(factory.orchestrator, SubsystemOrchestrator)
        assert isinstance(factory.config_manager, ConfigManager)
        assert factory.config_manager.base_config["initial_solar_capacity_kw"] == 50

        result = factory.run_simulation(max_hours=0.2, time_step=0.1)
        assert isinstance(result, dict)
        assert "simulation_time" in result
        assert isinstance(result["simulation_time"], (int, float))


class TestModularFactoryBridge:
    def test_hybrid_factory_simulate_step(self):
        hybrid = ModularFactoryBridge().create_hybrid_factory()

        assert hasattr(hybrid, "simulate_step")
        assert hasattr(hybrid, "module_states")

        hybrid.simulate_step(0.1)
