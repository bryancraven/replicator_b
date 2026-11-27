"""Package 1A: the built-in factory's production rules."""

import pytest

from self_replicating_factory_sim import CONFIG, Factory, ResourceType


def _factory(**overrides):
    config = dict(CONFIG)
    config["enable_weather"] = False
    config["enable_degradation"] = False
    config.update(overrides)
    return Factory(config)


def test_recycling_is_added_to_storage():
    factory = _factory()
    recipe = next(r for r in factory.recipes if False) if False else None
    from self_replicating_factory_sim import RECIPES
    recipe = next(r for r in RECIPES if r.output == ResourceType.BEARING)
    quantity = recipe.output_quantity
    required = recipe.inputs[ResourceType.STEEL] * quantity / recipe.output_quantity
    factory.waste_stream.add_waste(ResourceType.STEEL, required)
    before = factory.waste_stream.waste_inventory[ResourceType.STEEL]
    factory.create_production_task(ResourceType.BEARING, quantity)
    assert factory.storage.current_inventory[ResourceType.STEEL] > 0
    assert factory.waste_stream.waste_inventory[ResourceType.STEEL] < before


def test_task_does_not_consume_input_until_transport_finishes():
    factory = _factory()
    from self_replicating_factory_sim import RECIPES
    recipe = next(r for r in RECIPES if r.output == ResourceType.BEARING)
    need = recipe.inputs[ResourceType.STEEL] * recipe.output_quantity / recipe.output_quantity
    factory.storage.current_inventory[ResourceType.STEEL] = need * 5
    task = factory.create_production_task(ResourceType.BEARING, recipe.output_quantity)
    factory.task_queue.clear()
    stock_before = factory.storage.current_inventory[ResourceType.STEEL]
    assert factory.process_task(task) is False
    assert task.status == "awaiting_transport"
    assert factory.storage.current_inventory[ResourceType.STEEL] == stock_before
    assert task.transport_jobs

    factory.transport_system.completed_transports.extend(
        [job for _, _, job in list(factory.transport_system.transport_queue)]
    )
    # Jobs were queued, not yet moved to completed. Mark the scheduled jobs done.
    factory.transport_system.completed_transports = []
    for job_id in task.transport_jobs:
        factory.transport_system.completed_transports.append(type("J", (), {"job_id": job_id})())
    task.status = "queued"
    factory.blocked_tasks.pop(task.task_id, None)
    assert factory.process_task(task) is True
    assert factory.storage.current_inventory[ResourceType.STEEL] < stock_before


def test_learning_shortens_a_later_batch():
    factory = _factory()
    from self_replicating_factory_sim import RECIPES
    recipe = next(r for r in RECIPES if r.output == ResourceType.SILICON_ORE)
    module = factory.module_states["mining_001"]
    task = factory.create_production_task(ResourceType.SILICON_ORE, recipe.output_quantity)
    factory.task_queue.clear()
    first = factory.calculate_production_parameters(task, module)
    factory.completed_by_output[ResourceType.SILICON_ORE] = 10
    later = factory.calculate_production_parameters(task, module)
    assert later["process_time"] < first["process_time"]


def test_busy_module_energy_is_withdrawn_once():
    factory = _factory()
    factory.config["enable_thermal_management"] = False
    factory.energy_system.calculate_solar_generation = lambda *_a, **_k: 0.0
    for module in factory.module_states.values():
        if module.module_id != "mining_001":
            module.is_failed = True
    task = factory.create_production_task(ResourceType.SILICON_ORE, 10)
    factory.task_queue.clear()
    # Ore has no inputs, so it starts immediately.
    assert factory.process_task(task) is True
    factory.transport_system.transport_queue.clear()
    factory.transport_system.active_transports.clear()
    before = factory.energy_system.battery_charge_kwh
    factory.simulate_step(0.1)
    assert factory.energy_system.battery_charge_kwh == pytest.approx(before)


def test_agv_maintenance_returns_to_idle():
    from self_replicating_factory_sim import TransportSystem
    transport = TransportSystem({"agv_fleet_size": 1})
    agv = transport.agv_fleet["agv_000"]
    agv["maintenance_hours"] = 101
    transport.maintain_agvs(0.0)
    assert agv["status"] == "maintenance"
    transport.maintain_agvs(1.0)
    assert agv["status"] == "idle"


def test_full_storage_retries_deposit_without_second_production():
    factory = _factory()
    module = factory.module_states["mining_001"]
    module.current_task = "held"
    from self_replicating_factory_sim import RECIPES, Task
    recipe = next(r for r in RECIPES if r.output == ResourceType.SILICON_ORE)
    task = Task(
        task_id="task_store",
        priority=1,
        output=ResourceType.SILICON_ORE,
        quantity=1,
        recipe=recipe,
    )
    task.status = "active"
    task.assigned_module = module.module_id
    task.completion_time = 0
    task.actual_output = factory.storage.total_weight_capacity_tons * 2
    task.waste_generated = {}
    factory.active_tasks[task.task_id] = task
    factory.update_active_tasks()
    assert task.status == "awaiting_storage"
    assert task.task_id in factory.active_tasks
    produced = factory.completed_by_output[ResourceType.SILICON_ORE]
    factory.storage.total_weight_capacity_tons *= 4
    factory.storage.total_volume_m3 *= 4
    factory.update_active_tasks()
    assert task.status == "completed"
    assert factory.completed_by_output[ResourceType.SILICON_ORE] == produced + 1
    assert factory.storage.current_inventory[ResourceType.SILICON_ORE] == task.actual_output


def test_failed_module_gets_a_spare_that_can_run():
    factory = _factory()
    factory.config["redundancy_factor"] = 2
    factory.module_states["mining_001"].is_failed = True
    factory._ensure_spare("mining")
    task = factory.create_production_task(ResourceType.SILICON_ORE, 10)
    factory.task_queue.clear()
    assert factory.process_task(task) is True
    assert task.assigned_module != "mining_001"


def test_storage_distance_uses_the_layout():
    from self_replicating_factory_sim import TransportSystem
    transport = TransportSystem({"agv_fleet_size": 1})
    assert transport.calculate_distance("storage", "mining") != 100


def test_solar_panel_increases_capacity():
    factory = _factory()
    from self_replicating_factory_sim import RECIPES, Task
    recipe = next(r for r in RECIPES if r.output == ResourceType.SOLAR_PANEL)
    task = Task(
        task_id="task_panel",
        priority=1,
        output=ResourceType.SOLAR_PANEL,
        quantity=1,
        recipe=recipe,
    )
    task.status = "awaiting_storage"
    task.actual_output = 4
    task.waste_generated = {}
    task.assigned_module = "assembly_001"
    before = factory.energy_system.solar_capacity_kw
    factory.active_tasks[task.task_id] = task
    factory.update_active_tasks()
    assert factory.energy_system.solar_capacity_kw > before
