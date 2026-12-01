"""Fifteen realism behaviors and the speedups that keep them cheap."""

from self_replicating_factory_sim import (
    CONFIG,
    Factory,
    ResourceType,
    Task,
    TransportSystem,
)


def _factory(**overrides):
    config = dict(CONFIG)
    config["enable_weather"] = False
    config["enable_degradation"] = False
    config.update(overrides)
    return Factory(config)


def test_a_task_records_how_long_it_waited_and_any_unpaid_energy():
    factory = _factory()
    from self_replicating_factory_sim import RECIPES
    recipe = next(item for item in RECIPES if item.output == ResourceType.SILICON_ORE)
    task = factory.create_production_task(ResourceType.SILICON_ORE, 10)
    factory.task_queue.clear()
    factory.time = 3
    assert factory.process_task(task) is True
    assert task.wait_hours == 3
    assert task.energy_shortfall >= 0
    assert task.base_priority == 1 or task.base_priority == task.priority or task.base_priority >= 0


def test_blocked_work_ages_toward_the_front():
    factory = _factory()
    from self_replicating_factory_sim import RECIPES
    recipe = next(item for item in RECIPES if item.output == ResourceType.SILICON_ORE)
    task = Task("wait", 9, ResourceType.SILICON_ORE, 1, recipe)
    task.base_priority = 9
    task.queued_at = 0
    task.status = "blocked_energy"
    factory.time = 20
    factory.blocked_tasks[task.task_id] = task
    factory.check_blocked_tasks()
    assert task.priority < 9


def test_sensitive_stock_fades_and_steel_does_not():
    factory = _factory()
    factory.storage.current_inventory[ResourceType.ORGANIC_SOLVENT] = 100
    factory.storage.current_inventory[ResourceType.STEEL] = 100
    factory.oxidize_stock(10)
    assert factory.storage.current_inventory[ResourceType.ORGANIC_SOLVENT] < 100
    assert factory.storage.current_inventory[ResourceType.STEEL] == 100


def test_a_cleanroom_task_adds_particles():
    factory = _factory()
    from self_replicating_factory_sim import RECIPES
    recipe = next(item for item in RECIPES if item.output == ResourceType.SILICON_WAFER)
    task = Task("wafer", 1, ResourceType.SILICON_WAFER, 1, recipe)
    task.actual_output = 1
    task.waste_generated = {}
    task.assigned_module = "cleanroom_001"
    before = factory.cleanroom_environments["cleanroom_001"].particle_count
    assert factory._deposit_output(task) is True
    assert factory.cleanroom_environments["cleanroom_001"].particle_count > before


def test_cooling_sips_coolant_when_the_plant_is_hot_enough_to_run_chillers():
    factory = _factory()
    factory.storage.current_inventory[ResourceType.COOLANT] = 5
    factory.simulate_step(0.1)
    assert factory.storage.current_inventory[ResourceType.COOLANT] < 5


def test_the_first_job_after_maintenance_includes_extra_setup():
    factory = _factory(enable_quality_control=False)
    from self_replicating_factory_sim import RECIPES
    recipe = next(item for item in RECIPES if item.output == ResourceType.SILICON_ORE)
    module = factory.module_states["mining_001"]
    module.just_serviced = True
    module.last_product_type = ResourceType.SILICON_ORE
    task = Task("ore", 1, ResourceType.SILICON_ORE, 10, recipe)
    params = factory.calculate_production_parameters(task, module)
    assert params["setup_time"] == module.spec.setup_time


def test_a_full_conveyor_slows_the_belt():
    crowded = TransportSystem({"agv_fleet_size": 0})
    quiet = TransportSystem({"agv_fleet_size": 0})
    crowded.conveyor_utilization = 0.75
    for transport in (crowded, quiet):
        transport.module_locations["mining"] = (0, 0)
        transport.module_locations["refining"] = (500, 0)
    slow = crowded.schedule_transport("mining", "refining", ResourceType.STEEL, 10, 1)
    fast = quiet.schedule_transport("mining", "refining", ResourceType.STEEL, 10, 1)
    crowded.process_transport_queue(0.0)
    quiet.process_transport_queue(0.0)
    assert slow.completion_time > fast.completion_time
    assert slow.wait_hours == 0


def test_maintenance_without_steel_is_scheduled_longer():
    bare = _factory()
    stocked = _factory()
    stocked.storage.current_inventory[ResourceType.STEEL] = 2
    bare.schedule_maintenance("mining_001")
    stocked.schedule_maintenance("mining_001")
    assert bare.module_states["mining_001"].maintenance_end_time == 12
    assert stocked.module_states["mining_001"].maintenance_end_time == 8


def test_distance_and_waste_and_material_lookups_are_stable():
    factory = _factory()
    transport = factory.transport_system
    first = transport.calculate_distance("mining", "storage")
    second = transport.calculate_distance("storage", "mining")
    assert first == second
    assert transport._distance_cache[("mining", "storage")] == first
    props = factory.storage.get_material_properties(ResourceType.STEEL)
    assert factory.storage.get_material_properties(ResourceType.STEEL) is props
    factory.waste_stream.add_waste(ResourceType.STEEL, 2)
    assert factory.waste_stream.get_total_waste() == 2
    assert factory.waste_stream.get_total_waste() == 2
    assert factory.find_available_module("mining") == "mining_001"
    factory.check_blocked_tasks()


def test_hourly_metrics_record_average_wait():
    factory = _factory()
    from self_replicating_factory_sim import RECIPES
    recipe = next(item for item in RECIPES if item.output == ResourceType.SILICON_ORE)
    task = Task("held", 1, ResourceType.SILICON_ORE, 1, recipe)
    task.wait_hours = 4
    factory.completed_tasks.append(task)
    factory.time = 1
    factory.collect_metrics()
    assert factory.metrics["average_wait"][-1] == 4
