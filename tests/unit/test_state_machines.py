"""Lifecycle transitions and the production paths that use them."""

import time

import pytest

from self_replicating_factory_sim import (
    CONFIG,
    DEFAULT_TARGET_MODULES,
    RECIPES,
    AgvStatus,
    Factory,
    ModuleActivity,
    ResourceType,
    TaskStatus,
    TransportSystem,
    recipe_for,
)
from state_machines import IllegalTransition, TaskStatus as TaskStatusEnum, transition, TASK_TRANSITIONS


def _factory(**overrides):
    config = dict(CONFIG)
    config["enable_weather"] = False
    config["enable_degradation"] = False
    config.update(overrides)
    return Factory(config)


def test_illegal_task_transition_is_rejected():
    with pytest.raises(IllegalTransition):
        transition("task", TaskStatusEnum.QUEUED, TaskStatusEnum.COMPLETED, TASK_TRANSITIONS, TaskStatusEnum)


def test_agv_maintenance_returns_to_idle():
    transport = TransportSystem({"agv_fleet_size": 1})
    agv = transport.agv_fleet["agv_000"]
    agv["maintenance_hours"] = 101
    transport.maintain_agvs(0.0)
    assert agv["status"] == AgvStatus.MAINTENANCE
    transport.maintain_agvs(0.5)
    assert agv["status"] == AgvStatus.MAINTENANCE
    transport.maintain_agvs(1.0)
    assert agv["status"] == AgvStatus.IDLE


def test_transporting_agv_is_not_pulled_into_maintenance():
    transport = TransportSystem({"agv_fleet_size": 1})
    agv = transport.agv_fleet["agv_000"]
    agv["status"] = AgvStatus.TRANSPORTING
    agv["maintenance_hours"] = 500
    transport.maintain_agvs(0.0)
    assert agv["status"] == AgvStatus.TRANSPORTING


def test_full_storage_keeps_finished_output_until_space_exists():
    factory = _factory()
    module = factory.module_states["mining_001"]
    module.set_activity(ModuleActivity.BUSY, task_id="task_storage")
    recipe = recipe_for(ResourceType.SILICON_ORE)
    task = factory.create_production_task(ResourceType.SILICON_ORE, 1)
    # create_production_task queues a real task; use it as the finished job.
    factory.task_queue.clear()
    task.status = TaskStatus.ACTIVE
    task.assigned_module = module.module_id
    task.completion_time = 0
    task.actual_output = factory.storage.total_weight_capacity_tons * 2
    task.waste_generated = {}
    task.recipe = recipe
    factory.active_tasks[task.task_id] = task

    factory.update_active_tasks()
    assert task.status == TaskStatus.AWAITING_STORAGE
    assert task.task_id in factory.active_tasks
    assert module.activity == ModuleActivity.IDLE

    factory.storage.total_weight_capacity_tons *= 4
    factory.storage.total_volume_m3 *= 4
    factory.update_active_tasks()
    assert task.status == TaskStatus.COMPLETED
    assert task.task_id not in factory.active_tasks
    assert factory.storage.current_inventory[ResourceType.SILICON_ORE] == task.actual_output


def test_recycled_material_is_added_to_storage():
    factory = _factory()
    recipe = recipe_for(ResourceType.BEARING)
    quantity = recipe.output_quantity
    required = recipe.inputs[ResourceType.STEEL] * quantity / recipe.output_quantity
    factory.waste_stream.add_waste(ResourceType.STEEL, required)
    waste_before = factory.waste_stream.waste_inventory[ResourceType.STEEL]

    factory.create_production_task(ResourceType.BEARING, quantity)

    credited = factory.storage.current_inventory[ResourceType.STEEL]
    assert credited > 0
    assert factory.waste_stream.waste_inventory[ResourceType.STEEL] < waste_before


def test_learning_curve_shortens_later_batches():
    factory = _factory()
    recipe = recipe_for(ResourceType.SILICON_ORE)
    module = factory.module_states["mining_001"]
    task = factory.create_production_task(ResourceType.SILICON_ORE, recipe.output_quantity)
    factory.task_queue.clear()
    first = factory.calculate_production_parameters(task, module)
    factory.completed_by_output[ResourceType.SILICON_ORE] = 10
    later = factory.calculate_production_parameters(task, module)
    assert later["process_time"] < first["process_time"]


def test_busy_module_power_is_not_charged_twice():
    factory = _factory()
    factory.config["enable_thermal_management"] = False
    factory.energy_system.calculate_solar_generation = lambda *_args, **_kwargs: 0.0
    for module in factory.module_states.values():
        if module.module_id != "mining_001":
            module.set_activity(ModuleActivity.FAILED)
    factory.transport_system.transport_queue.clear()
    factory.transport_system.active_transports.clear()

    task = factory.create_production_task(ResourceType.SILICON_ORE, 10)
    factory.task_queue.clear()
    factory.time = 0
    assert factory.process_task(task)
    assert factory.module_states["mining_001"].activity == ModuleActivity.BUSY

    factory.transport_system.transport_queue.clear()
    factory.transport_system.active_transports.clear()
    before = factory.energy_system.battery_charge_kwh
    factory.simulate_step(0.1)
    assert factory.energy_system.battery_charge_kwh == pytest.approx(before)


def test_thermal_flag_off_does_not_block_on_cooling():
    factory = _factory()
    factory.thermal_system.cooling_capacity = 0
    task = factory.create_production_task(ResourceType.SILICON_ORE, 10)
    factory.task_queue.clear()
    factory.time = 0
    assert factory.process_task(task) is False
    assert task.status == TaskStatus.BLOCKED_THERMAL

    factory.config["enable_thermal_management"] = False
    task.status = TaskStatus.QUEUED
    task.last_block_status = None
    assert factory.process_task(task) is True
    assert task.status == TaskStatus.ACTIVE


def test_every_recipe_input_and_target_module_has_a_recipe():
    outputs = {recipe.output for recipe in RECIPES}
    for recipe in RECIPES:
        missing = [name for name in recipe.inputs if name not in outputs]
        assert missing == [], recipe.output
    for module in DEFAULT_TARGET_MODULES:
        assert recipe_for(module) is not None


def test_bounded_step_loop_stays_responsive():
    factory = _factory()
    factory.create_production_task(ResourceType.SILICON_ORE, 100)
    started = time.perf_counter()
    for _ in range(500):
        factory.simulate_step(0.1)
    elapsed = time.perf_counter() - started
    assert factory.completed_tasks
    assert elapsed < 15
