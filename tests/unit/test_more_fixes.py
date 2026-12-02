"""Follow-on fixes: charge rate, waste, quality target, limits, metrics."""

from self_replicating_factory_sim import (
    CONFIG,
    Factory,
    Recipe,
    ResourceType,
    Task,
    TransportSystem,
)
from dynamic_subsystems import DynamicSoftwareProductionSystem


def _factory(**overrides):
    config = dict(CONFIG)
    config["enable_weather"] = False
    config["enable_degradation"] = False
    config.update(overrides)
    return Factory(config)


def test_agv_charges_ten_percent_per_hour():
    transport = TransportSystem({"agv_fleet_size": 1})
    agv = transport.agv_fleet["agv_000"]
    agv["battery_level"] = 0.2
    agv["status"] = "charging"
    transport.maintain_agvs(0.0)
    transport.maintain_agvs(1.0)
    assert abs(agv["battery_level"] - 0.3) < 1e-9


def test_agv_battery_does_not_go_negative():
    transport = TransportSystem({"agv_fleet_size": 1, "conveyor_length_m": 1})
    transport.module_locations["mining"] = (0, 0)
    transport.module_locations["refining"] = (5000, 0)
    agv = transport.agv_fleet["agv_000"]
    agv["battery_level"] = 0.25
    job = transport.schedule_transport("mining", "refining", ResourceType.STEEL, 100, 1)
    transport.process_transport_queue(0.0)
    assert job.assigned_vehicle == "agv_000"
    assert agv["battery_level"] == 0.0


def test_recipe_waste_products_are_counted():
    factory = _factory(enable_quality_control=False)
    recipe = Recipe(
        ResourceType.STEEL, 10, {ResourceType.IRON_ORE: 1}, 1, 1, "refining",
        waste_products={ResourceType.IRON_ORE: 2},
    )
    task = Task("t", 1, ResourceType.STEEL, 10, recipe)
    params = factory.calculate_production_parameters(task, factory.module_states["refining_001"])
    assert params["waste_generated"][ResourceType.IRON_ORE] == 2


def test_below_target_quality_adds_rework_waste():
    factory = _factory(target_quality_rate=1.0)
    factory.module_states["mining_001"].current_efficiency = 0.5
    recipe = next(r for r in __import__("self_replicating_factory_sim", fromlist=["RECIPES"]).RECIPES
                  if r.output == ResourceType.SILICON_ORE)
    task = factory.create_production_task(ResourceType.SILICON_ORE, recipe.output_quantity)
    factory.task_queue.clear()
    params = factory.calculate_production_parameters(task, factory.module_states["mining_001"])
    quality = params["expected_yield"] / task.quantity
    shortfall = max(0.0, 1.0 - quality)
    assert shortfall > 0
    assert params["waste_generated"].get(ResourceType.PLASTIC, 0) >= task.quantity * shortfall


def test_parallel_limit_stops_a_second_module():
    factory = _factory(parallel_processing_limit=1)
    first = factory.module_states["mining_001"]
    first.current_task = "busy"
    spare = factory.module_states["mining_001"]
    from self_replicating_factory_sim import ModuleState
    factory.module_states["mining_002"] = ModuleState("mining_002", "mining", spare.spec)
    assert factory.find_available_module("mining") is None


def test_short_maintenance_interval_is_honored():
    factory = _factory(enable_degradation=True, maintenance_interval_hours=1.0)
    state = factory.module_states["mining_001"]
    state.time_since_maintenance = 2.0
    assert state.update_condition(0.0, factory.config) == "MAINTENANCE_REQUIRED"


def test_software_version_is_stored_on_the_producer():
    factory = _factory()
    from self_replicating_factory_sim import RECIPES
    recipe = next(r for r in RECIPES if r.output == ResourceType.PLC_PROGRAM)
    task = Task("sw", 1, ResourceType.PLC_PROGRAM, 1, recipe)
    task.status = "awaiting_storage"
    task.actual_output = 1
    task.process_time = 2
    task.assigned_module = "software_001"
    task.waste_generated = {}
    factory.active_tasks[task.task_id] = task
    factory.update_active_tasks()
    assert factory.module_states["software_001"].software_version


def test_dynamic_software_reliability_uses_bug_rate():
    system = DynamicSoftwareProductionSystem()
    assert system.calculate_software_reliability(ResourceType.PLC_PROGRAM) == 0.95
    package = system.develop_software(ResourceType.PLC_PROGRAM, 10)
    assert system.calculate_software_reliability(ResourceType.PLC_PROGRAM) == 1.0 - package["bug_rate"]


def test_metrics_record_power_quality_and_failures():
    factory = _factory()
    factory.module_states["mining_001"].is_failed = True
    factory.time = 1.0
    factory.collect_metrics()
    assert factory.metrics["energy_consumed"]
    assert factory.metrics["tasks_failed"][-1] >= 1
    assert factory.metrics["quality_rate"]


def test_temperature_moves_off_the_placeholder():
    factory = _factory()
    module = factory.module_states["mining_001"]
    module.current_task = "busy"
    factory._update_module_temperatures()
    assert module.temperature != 22.0


def test_worn_battery_delivers_less_energy():
    fresh = _factory(enable_degradation=True)
    worn = _factory(enable_degradation=True)
    worn.energy_system.battery_cycles = 5000
    fresh.energy_system.battery_charge_kwh = 800
    worn.energy_system.battery_charge_kwh = 800
    fresh.energy_system.update_battery(-10000, 1)
    worn.energy_system.update_battery(-10000, 1)
    assert worn.energy_system.battery_charge_kwh > fresh.energy_system.battery_charge_kwh


def test_dependency_check_uses_the_completed_id_set():
    factory = _factory()
    from self_replicating_factory_sim import RECIPES
    recipe = next(r for r in RECIPES if r.output == ResourceType.SILICON_ORE)
    task = Task("child", 1, ResourceType.SILICON_ORE, 1, recipe)
    task.dependencies.add("missing")
    assert factory.process_task(task) is False
    assert task.status == "blocked_dependencies"
    factory.completed_task_ids.add("missing")
    factory.completed_tasks.clear()
    task.status = "queued"
    factory.blocked_tasks.pop(task.task_id, None)
    assert factory.process_task(task) is True


def test_conveyor_ignores_loads_beyond_its_length():
    transport = TransportSystem({"agv_fleet_size": 1, "conveyor_length_m": 10})
    job = transport.schedule_transport("mining", "refining", ResourceType.STEEL, 50, 1)
    transport.process_transport_queue(0.0)
    assert job.assigned_vehicle == "agv_000"
    assert job.via_conveyor is False
    assert transport.conveyor_utilization == 0.0
    transport.update_active_transports(job.completion_time)
    assert transport.conveyor_utilization == 0.0


def test_busy_module_is_billed_after_prepaid_energy_runs_out():
    factory = _factory()
    factory.config["enable_thermal_management"] = False
    factory.energy_system.calculate_solar_generation = lambda *_a, **_k: 0.0
    for module in factory.module_states.values():
        if module.module_id != "mining_001":
            module.is_failed = True
    factory.energy_system.battery_charge_kwh = 900
    import copy
    mining = factory.module_states["mining_001"]
    mining.spec = copy.copy(mining.spec)
    mining.spec.max_throughput = 1.0
    task = factory.create_production_task(ResourceType.SILICON_ORE, 10)
    factory.task_queue.clear()
    assert factory.process_task(task) is True
    assert task.energy_prepaid == 500
    task.energy_prepaid = 0.0
    factory.transport_system.transport_queue.clear()
    factory.transport_system.active_transports.clear()
    before = factory.energy_system.battery_charge_kwh
    unpaid = task.energy_shortfall
    factory.simulate_step(0.1)
    assert factory.energy_system.battery_charge_kwh == before - 5.0 - unpaid
    assert task.energy_shortfall == 0


def test_checkpoint_restores_learning_count_and_software(tmp_path):
    factory = _factory()
    factory.completed_by_output[ResourceType.STEEL] = 4
    factory.module_states["software_001"].software_version = "v1.0"
    factory.module_states["software_001"].software_reliability = 0.91
    factory.module_states["software_001"].temperature = 31.5
    path = tmp_path / "checkpoint.json"
    factory.save_checkpoint(str(path))
    restored = _factory()
    restored.load_checkpoint(str(path))
    assert restored.completed_by_output[ResourceType.STEEL] == 4
    assert restored.module_states["software_001"].software_version == "v1.0"
    assert restored.module_states["software_001"].software_reliability == 0.91
    assert restored.module_states["software_001"].temperature == 31.5


def test_new_module_ids_do_not_collide_with_a_spare():
    factory = _factory()
    from self_replicating_factory_sim import ModuleState, RECIPES
    spec = factory.module_states["mining_001"].spec
    factory.module_states["mining_spare"] = ModuleState("mining_spare", "mining", spec)
    recipe = next(r for r in RECIPES if r.output == ResourceType.MINING_MODULE)
    task = Task("mod", 1, ResourceType.MINING_MODULE, 1, recipe)
    task.status = "awaiting_storage"
    task.actual_output = 1
    task.assigned_module = "assembly_001"
    task.waste_generated = {}
    factory.active_tasks[task.task_id] = task
    assert factory._deposit_output(task) is True
    assert "mining_002" in factory.module_states
    assert factory.module_states["mining_spare"].module_type == "mining"


def test_transport_time_flag_skips_the_wait():
    factory = _factory(enable_transport_time=False)
    factory.energy_system.calculate_solar_generation = lambda *_a, **_k: 0.0
    factory.energy_system.battery_capacity_kwh = 100000
    factory.energy_system.battery_charge_kwh = 50000
    factory.storage.current_inventory[ResourceType.IRON_ORE] = 1000
    factory.storage.current_inventory[ResourceType.CARBON_ORE] = 100
    from self_replicating_factory_sim import RECIPES
    recipe = next(r for r in RECIPES if r.output == ResourceType.STEEL)
    task = Task("steel", 1, ResourceType.STEEL, recipe.output_quantity, recipe)
    assert factory.process_task(task) is True
    assert task.status == "active"
    assert task.transport_jobs == []
    assert factory.storage.current_inventory[ResourceType.IRON_ORE] == 400


def test_recipe_energy_raises_the_bill_above_equipment_draw():
    factory = _factory(enable_quality_control=False)
    recipe = Recipe(
        ResourceType.SILICON_ORE, 1, {}, 5000, 0.1, "mining",
    )
    task = Task("energy", 1, ResourceType.SILICON_ORE, 1, recipe)
    params = factory.calculate_production_parameters(task, factory.module_states["mining_001"])
    assert params["energy_required"] == 5000


def test_named_materials_are_inputs_to_a_downstream_recipe():
    from self_replicating_factory_sim import RECIPES
    consumers = {}
    for recipe in RECIPES:
        for name in recipe.inputs:
            consumers.setdefault(name, set()).add(recipe.output)
    assert ResourceType.HYDROCHLORIC_ACID in consumers
    assert ResourceType.SODIUM_HYDROXIDE in consumers
    assert ResourceType.SILICONE in consumers
    assert ResourceType.DAMPER in consumers
    assert ResourceType.PRINTER_HEAD_3D in consumers
    assert ResourceType.FURNACE_ELEMENT in consumers
    assert any(recipe.output == ResourceType.FURNACE_ELEMENT for recipe in RECIPES)


def test_oversized_load_does_not_block_the_transport_queue():
    transport = TransportSystem({"agv_fleet_size": 1})
    heavy = transport.schedule_transport("storage", "assembly", ResourceType.STEEL, 2500, 1)
    small = transport.schedule_transport("storage", "mining", ResourceType.IRON_ORE, 50, 2)
    transport.process_transport_queue(0.0)
    assert small.via_conveyor or small.assigned_vehicle
    assert heavy.job_id not in transport.active_transports
    assert any(item[2].job_id == heavy.job_id for item in transport.transport_queue)


def test_chemical_module_steel_is_split_across_agvs():
    factory = _factory()
    factory.config["enable_thermal_management"] = False
    factory.energy_system.battery_charge_kwh = 1e9
    from self_replicating_factory_sim import RECIPES
    recipe = next(r for r in RECIPES if r.output == ResourceType.CHEMICAL_MODULE)
    task = Task("chem", 1, ResourceType.CHEMICAL_MODULE, 1, recipe)
    assert factory.process_task(task) is False
    assert task.status == "awaiting_transport"
    steel = [
        job for _priority, _job_id, job in factory.transport_system.transport_queue
        if job.resource_type == ResourceType.STEEL
    ]
    assert len(steel) >= 2
    assert abs(sum(job.quantity for job in steel) - 2500) < 1e-6
    assert all(job.quantity <= 2000 for job in steel)


def test_transport_job_ids_stay_unique_after_the_queue_drains():
    transport = TransportSystem({"agv_fleet_size": 1})
    first = transport.schedule_transport("mining", "refining", ResourceType.STEEL, 100, 1)
    transport.process_transport_queue(0.0)
    second = transport.schedule_transport("mining", "refining", ResourceType.STEEL, 100, 1)
    assert first.job_id != second.job_id


def test_trimmed_transport_log_still_counts_as_delivered():
    factory = _factory()
    from self_replicating_factory_sim import RECIPES
    recipe = next(r for r in RECIPES if r.output == ResourceType.STEEL)
    task = Task("steel", 1, ResourceType.STEEL, recipe.output_quantity, recipe)
    job = factory.transport_system.schedule_transport(
        "storage", "refining", ResourceType.IRON_ORE, 10, 1
    )
    task.transport_jobs = [job.job_id]
    factory.transport_system.process_transport_queue(0.0)
    factory.transport_system.update_active_transports(job.completion_time or 0.0)
    factory.transport_system.completed_transports.clear()
    assert factory._inputs_delivered(task)


def test_solvent_can_be_stored_beside_ore():
    from self_replicating_factory_sim import StorageSystem
    store = StorageSystem(1000, 1000)
    assert store.add_resource(ResourceType.IRON_ORE, 10)
    ok, reason = store.can_store(ResourceType.ORGANIC_SOLVENT, 10)
    assert ok, reason


def test_setup_product_is_recorded_only_when_the_task_starts():
    factory = _factory()
    from self_replicating_factory_sim import RECIPES
    recipe = next(r for r in RECIPES if r.output == ResourceType.SILICON_ORE)
    task = Task("ore", 1, ResourceType.SILICON_ORE, 10, recipe)
    module = factory.module_states["mining_001"]
    factory.calculate_production_parameters(task, module)
    assert module.last_product_type is None
    assert factory.process_task(task) is True
    assert module.last_product_type == ResourceType.SILICON_ORE


def test_finished_output_does_not_create_a_fake_haul():
    factory = _factory()
    from self_replicating_factory_sim import RECIPES
    recipe = next(r for r in RECIPES if r.output == ResourceType.SILICON_ORE)
    task = Task("done", 1, ResourceType.SILICON_ORE, 1, recipe)
    task.status = "active"
    task.assigned_module = "mining_001"
    task.completion_time = 0
    task.actual_output = 1
    task.waste_generated = {}
    factory.active_tasks[task.task_id] = task
    factory.update_active_tasks()
    assert task.status == "completed"
    assert factory.transport_system.transport_queue == []


def test_checkpoint_restores_waste(tmp_path):
    factory = _factory()
    factory.waste_stream.add_waste(ResourceType.STEEL, 4.5)
    path = tmp_path / "waste.json"
    factory.save_checkpoint(str(path))
    restored = _factory()
    restored.load_checkpoint(str(path))
    assert restored.waste_stream.waste_inventory[ResourceType.STEEL] == 4.5


def test_finished_targets_are_not_queued_again_and_the_run_stops(capsys):
    factory = _factory()
    for target in factory.replication_targets():
        factory.completed_by_output[target] = 1
    factory.run_simulation(max_hours=5, max_wall_time_seconds=20)
    assert factory.time < 1.0
    assert factory.task_queue == []
    assert "ULTRA-REALISTIC REPLICATION COMPLETE" in capsys.readouterr().out


def test_energy_block_is_not_a_permanent_stall():
    factory = _factory()
    from self_replicating_factory_sim import RECIPES
    recipe = next(r for r in RECIPES if r.output == ResourceType.SILICON_ORE)
    task = Task("wait", 1, ResourceType.SILICON_ORE, 1, recipe)
    task.status = "blocked_energy"
    factory.blocked_tasks[task.task_id] = task
    assert factory._permanently_stuck() is False
    task.status = "blocked_resources"
    assert factory._permanently_stuck() is True


def test_diagram_uses_recipe_inputs_for_refining():
    from visualize_factory_system import FactoryVisualizer, ResourceType as VizType
    visualizer = FactoryVisualizer()
    refining_inputs = visualizer.dependencies[VizType.REFINING_MODULE]
    assert VizType.FURNACE_ELEMENT in refining_inputs
    assert VizType.CONTROL_BOARD in refining_inputs
