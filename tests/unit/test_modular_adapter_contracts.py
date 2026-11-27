"""Modular factory can tick without calling missing methods."""

import json

from modular_factory_adapter import ModularFactory, ModularFactoryBridge, SoftwareSystemWrapper
from modular_framework import EventBus, SimulationContext, SubsystemConfig, UpdateStrategy
from self_replicating_factory_sim import ResourceType


def test_short_modular_run_does_not_crash(capsys):
    factory = ModularFactory({"initial_solar_capacity_kw": 50, "enable_weather": False})
    result = factory.run_simulation(max_hours=0.2, time_step=0.1)
    captured = capsys.readouterr()
    assert "simulation_time" in result
    assert result["simulation_time"] > 0
    assert factory.engine.task_queue or factory.engine.active_tasks or factory.engine.blocked_tasks
    assert "ULTRA-REALISTIC REPLICATION" not in captured.out
    assert factory.orchestrator is not None
    factory.set_update_strategy(UpdateStrategy.SEQUENTIAL)


def test_recycled_waste_is_credited_to_storage():
    factory = ModularFactory({"enable_weather": False})
    waste = factory.orchestrator.subsystems["waste"]
    storage = factory.orchestrator.subsystems["storage"]
    waste.waste_stream.add_waste(ResourceType.STEEL, 10)
    context = SimulationContext(time=0.0, delta_time=0.1, resources={}, modules={}, tasks=[])
    result = waste.update(0.1, context)
    factory._process_update_results({"waste": result})
    assert storage.storage[ResourceType.STEEL] > 0


def test_software_package_is_developed_once():
    wrapper = SoftwareSystemWrapper()
    wrapper.initialize(SubsystemConfig({}), EventBus())
    wrapper.software_system.development_hours[ResourceType.PLC_PROGRAM] = 0
    context = SimulationContext(time=0.0, delta_time=1.0, resources={}, modules={}, tasks=[])
    wrapper.update(1.0, context)
    first = len(wrapper.software_system.software_library)
    wrapper.update(1.0, context)
    assert first == 1
    assert len(wrapper.software_system.software_library) == first


def test_bridge_hooks_simulate_step():
    bridge = ModularFactoryBridge({"enable_weather": False, "enable_degradation": False})
    factory = bridge.create_hybrid_factory()
    assert factory.simulate_step.__name__ == "wrapped_step"
    factory.simulate_step(0.1)
    assert factory.time == 0.1


def test_modular_report_is_json(capsys):
    factory = ModularFactory({"initial_solar_capacity_kw": 50, "enable_weather": False})
    for target in factory._ensure_engine().replication_targets():
        factory.engine.completed_by_output[target] = 1
    factory._targets_queued = True
    result = factory.run_simulation(max_hours=0.2, time_step=0.1)
    json.dumps(result)
    assert isinstance(result["event_history"], list)
    capsys.readouterr()


def test_spec_recipes_install_on_the_engine():
    from factory_builder import create_factory_from_spec
    built = create_factory_from_spec("specs/minimal.spec")
    engine = built._ensure_engine()
    assert engine.recipes
    first = engine.recipes[0]
    assert engine._recipe_for(first.output) is first
