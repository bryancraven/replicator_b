"""Realism pass: materials, energy, logistics, equipment, environment, copy."""

import math

from self_replicating_factory_sim import (
    CONFIG,
    PANEL_CLEANING_INTERVAL_DAYS,
    Factory,
    ResourceType,
    StorageSystem,
    Task,
    TransportSystem,
)


def _factory(**overrides):
    config = dict(CONFIG)
    config["enable_weather"] = False
    config["enable_degradation"] = False
    config.update(overrides)
    return Factory(config)


def test_steel_occupies_less_volume_than_the_same_mass_of_plastic():
    store = StorageSystem(1000, 1000)
    steel = store.get_material_properties(ResourceType.STEEL)
    plastic = store.get_material_properties(ResourceType.PLASTIC)
    assert steel[0] > plastic[0]
    assert 78 / steel[0] < 78 / plastic[0]


def test_empty_ore_deposit_blocks_mining():
    factory = _factory()
    factory.ore_reserves[ResourceType.SILICON_ORE] = 0
    from self_replicating_factory_sim import RECIPES
    recipe = next(r for r in RECIPES if r.output == ResourceType.SILICON_ORE)
    task = Task("ore", 1, ResourceType.SILICON_ORE, 10, recipe)
    assert factory.process_task(task) is False
    assert task.status == "blocked_resources"


def test_lower_ore_grade_cuts_the_batch():
    factory = _factory(enable_quality_control=False)
    from self_replicating_factory_sim import RECIPES
    recipe = next(r for r in RECIPES if r.output == ResourceType.SILICON_ORE)
    task = Task("ore", 1, ResourceType.SILICON_ORE, 10, recipe)
    full = factory.calculate_production_parameters(task, factory.module_states["mining_001"])
    factory.ore_grade[ResourceType.SILICON_ORE] = 0.5
    lean = factory.calculate_production_parameters(task, factory.module_states["mining_001"])
    assert lean["expected_yield"] == full["expected_yield"] * 0.5


def test_shorter_window_discharges_less_of_the_battery():
    short = _factory()
    long = _factory()
    short.energy_system.battery_charge_kwh = 900
    long.energy_system.battery_charge_kwh = 900
    short.energy_system.update_battery(-10000, 0.1)
    long.energy_system.update_battery(-10000, 1.0)
    assert short.energy_system.battery_charge_kwh > long.energy_system.battery_charge_kwh


def test_hot_ambient_cuts_the_flat_solar_day():
    cool = _factory()
    hot = _factory()
    hot.energy_system.config["ambient_temperature"] = 45
    cool_kw = cool.energy_system.calculate_solar_generation(12, 180)
    hot_kw = hot.energy_system.calculate_solar_generation(12, 180)
    assert hot_kw < cool_kw


def test_power_and_control_are_on_the_layout():
    transport = TransportSystem({"agv_fleet_size": 1})
    assert transport.calculate_distance("storage", "power") != 100
    assert transport.calculate_distance("storage", "control") != 100


def test_a_heavier_load_drains_more_battery():
    light = TransportSystem({"agv_fleet_size": 1, "conveyor_length_m": 1})
    heavy = TransportSystem({"agv_fleet_size": 1, "conveyor_length_m": 1})
    for transport, quantity in ((light, 100), (heavy, 2000)):
        transport.module_locations["mining"] = (0, 0)
        transport.module_locations["refining"] = (200, 0)
        transport.agv_fleet["agv_000"]["battery_level"] = 1.0
        transport.schedule_transport("mining", "refining", ResourceType.STEEL, quantity, 1)
        transport.process_transport_queue(0.0)
    assert heavy.agv_fleet["agv_000"]["battery_level"] < light.agv_fleet["agv_000"]["battery_level"]


def test_congestion_lengthens_the_same_trip():
    quiet = TransportSystem({"agv_fleet_size": 1, "conveyor_length_m": 1})
    busy = TransportSystem({"agv_fleet_size": 1, "conveyor_length_m": 1})
    for transport in (quiet, busy):
        transport.module_locations["mining"] = (0, 0)
        transport.module_locations["refining"] = (1000, 0)
    busy.active_transports = {f"pad_{i}": object() for i in range(4)}
    quiet_job = quiet.schedule_transport("mining", "refining", ResourceType.STEEL, 200, 1)
    busy_job = busy.schedule_transport("mining", "refining", ResourceType.STEEL, 200, 1)
    quiet.process_transport_queue(0.0)
    busy.process_transport_queue(0.0)
    assert busy_job.completion_time > quiet_job.completion_time


def test_failure_probability_stays_inside_zero_and_one():
    factory = _factory(enable_degradation=True)
    module = factory.module_states["mining_001"]
    assert module.failure_probability(0) == 0
    huge = module.failure_probability(module.spec.mtbf_hours * 10)
    assert 0 < huge <= 1
    assert huge == 1 - math.exp(-10)


def test_a_hot_module_yields_less_than_a_cool_one():
    import random
    cool = _factory()
    hot = _factory()
    from self_replicating_factory_sim import RECIPES
    recipe = next(r for r in RECIPES if r.output == ResourceType.SILICON_ORE)
    task = Task("ore", 1, ResourceType.SILICON_ORE, 10, recipe)
    cool_module = cool.module_states["mining_001"]
    hot_module = hot.module_states["mining_001"]
    hot_module.temperature = 40
    random.seed(2)
    cool_yield = cool.calculate_production_parameters(task, cool_module)["expected_yield"]
    random.seed(2)
    hot_yield = hot.calculate_production_parameters(task, hot_module)["expected_yield"]
    assert hot_yield < cool_yield


def test_maintenance_without_a_spare_restores_less(tmp_path):
    stocked = _factory()
    bare = _factory()
    stocked.storage.current_inventory[ResourceType.STEEL] = 5
    for factory in (stocked, bare):
        module = factory.module_states["mining_001"]
        module.current_efficiency = 0.5
        module.is_in_maintenance = True
        module.maintenance_end_time = 0
        factory.time = 1
        factory.update_maintenance()
    assert stocked.module_states["mining_001"].current_efficiency == 0.55
    assert bare.module_states["mining_001"].current_efficiency == 0.51
    assert stocked.storage.current_inventory[ResourceType.STEEL] == 4


def test_a_waste_pile_trims_yield():
    factory = _factory()
    assert factory._waste_yield_factor() == 1
    factory.waste_stream.add_waste(ResourceType.STEEL, 100)
    assert factory._waste_yield_factor() < 1


def test_a_hotter_day_asks_for_more_cooling():
    factory = _factory()
    cool = factory.thermal_system.calculate_cooling_requirement(1000)
    factory.thermal_system.ambient_temp = 40
    hot = factory.thermal_system.calculate_cooling_requirement(1000)
    assert hot > cool


def test_a_hot_module_makes_more_heat():
    factory = _factory()
    module = factory.module_states["mining_001"]
    module.current_task = "busy"
    module.temperature = 22
    cool = factory.thermal_system.calculate_module_heat(factory.module_states)
    module.temperature = 60
    hot = factory.thermal_system.calculate_module_heat(factory.module_states)
    assert hot > cool


def test_a_power_module_adds_battery_and_a_transport_module_adds_an_agv():
    factory = _factory()
    from self_replicating_factory_sim import RECIPES
    power = next(r for r in RECIPES if r.output == ResourceType.POWER_MODULE)
    transport = next(r for r in RECIPES if r.output == ResourceType.TRANSPORT_MODULE)
    before_kwh = factory.energy_system.battery_capacity_kwh
    before_fleet = len(factory.transport_system.agv_fleet)
    for recipe, output in ((power, ResourceType.POWER_MODULE), (transport, ResourceType.TRANSPORT_MODULE)):
        task = Task(output.value, 1, output, 1, recipe)
        task.actual_output = 1
        task.waste_generated = {}
        task.assigned_module = "assembly_001"
        assert factory._deposit_output(task)
    assert factory.energy_system.battery_capacity_kwh == before_kwh + 100
    assert len(factory.transport_system.agv_fleet) == before_fleet + 1


def test_dirty_panels_generate_less_until_they_are_washed():
    import random
    factory = _factory(enable_weather=True)
    panels = factory.energy_system
    panels.days_since_cleaning = 40
    random.seed(3)
    dirty = panels.calculate_solar_generation(12, 120)
    panels.wash_panels()
    random.seed(3)
    clean = panels.calculate_solar_generation(12, 120)
    assert clean > dirty
    panels.days_since_cleaning = PANEL_CLEANING_INTERVAL_DAYS
    factory.simulate_step(0.1)
    assert panels.days_since_cleaning < 1


def test_a_low_battery_makes_the_same_trip_slower():
    def trip(level):
        transport = TransportSystem({"agv_fleet_size": 1, "conveyor_length_m": 1})
        transport.module_locations["mining"] = (0, 0)
        transport.module_locations["refining"] = (1000, 0)
        transport.agv_fleet["agv_000"]["battery_level"] = level
        job = transport.schedule_transport("mining", "refining", ResourceType.STEEL, 200, 1)
        transport.process_transport_queue(0.0)
        return job.completion_time
    assert trip(0.25) > trip(1.0)


def test_checkpoint_keeps_ore_panels_and_agv_charge(tmp_path):
    factory = _factory()
    factory.ore_reserves[ResourceType.SILICON_ORE] = 12
    factory.ore_grade[ResourceType.SILICON_ORE] = 0.4
    factory.energy_system.panel_age_days = 10
    factory.energy_system.days_since_cleaning = 6
    factory.transport_system.agv_fleet["agv_000"]["battery_level"] = 0.42
    path = tmp_path / "state.json"
    factory.save_checkpoint(str(path))
    restored = _factory()
    restored.load_checkpoint(str(path))
    assert restored.ore_reserves[ResourceType.SILICON_ORE] == 12
    assert restored.ore_grade[ResourceType.SILICON_ORE] == 0.4
    assert restored.energy_system.panel_age_days == 10
    assert restored.energy_system.days_since_cleaning == 6
    assert restored.transport_system.agv_fleet["agv_000"]["battery_level"] == 0.42


def test_a_missing_cleanroom_is_opened_on_a_capable_module():
    factory = _factory()
    del factory.cleanroom_environments["cleanroom_001"]
    from self_replicating_factory_sim import RECIPES
    recipe = next(r for r in RECIPES if r.output == ResourceType.SILICON_WAFER)
    task = Task("wafer", 1, ResourceType.SILICON_WAFER, 10, recipe)
    params = factory.calculate_production_parameters(task, factory.module_states["cleanroom_001"])
    assert params is not None
    assert "cleanroom_001" in factory.cleanroom_environments


def test_material_efficiency_uses_finished_output_and_waste(capsys):
    factory = _factory()
    from self_replicating_factory_sim import RECIPES
    recipe = next(r for r in RECIPES if r.output == ResourceType.SILICON_ORE)
    task = Task("done", 1, ResourceType.SILICON_ORE, 10, recipe)
    task.actual_output = 8
    factory.completed_tasks.append(task)
    factory.waste_stream.add_waste(ResourceType.STEEL, 2)
    report = factory.generate_final_report()
    assert report["final_status"]["material_efficiency"] == 0.8
    capsys.readouterr()


def test_hourly_metrics_include_soiling_and_fleet_size():
    factory = _factory()
    factory.time = 1.0
    factory.energy_system.days_since_cleaning = 4
    factory.collect_metrics()
    assert factory.metrics["panel_soiling_days"][-1] == 4
    assert factory.metrics["agv_count"][-1] == len(factory.transport_system.agv_fleet)


def test_replication_manifest_names_the_copy():
    factory = _factory()
    manifest = factory.replication_manifest()
    assert manifest["complete"] is False
    assert manifest["agv_count"] == factory.config["agv_fleet_size"]
    for target in factory.replication_targets():
        factory.completed_by_output[target] = 1
    assert factory.replication_manifest()["complete"] is True
