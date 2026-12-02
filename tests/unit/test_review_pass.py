"""Review fixes: one battery, honest yield, spec settings that reach the engine."""

import pytest

from spec_loader import SpecLoader
from self_replicating_factory_sim import CONFIG, Factory, Recipe, ResourceType, Task


def _factory(**overrides):
    config = dict(CONFIG)
    config["enable_weather"] = False
    config["enable_degradation"] = False
    config.update(overrides)
    return Factory(config)


def test_battery_capacity_follows_config_and_stays_1000_by_default():
    factory = _factory()
    assert factory.energy_system.battery_capacity_kwh == 1000
    assert factory.config["battery_capacity_kwh"] == 1000
    larger = _factory(battery_capacity_kwh=2000, initial_solar_capacity_kw=500)
    assert larger.energy_system.battery_capacity_kwh == 2000
    assert larger.energy_system.battery_charge_kwh == 1000


def test_small_order_does_not_mint_a_minimum_batch():
    factory = _factory()
    task = factory.create_production_task(ResourceType.CERAMIC, 0.002, priority=1)
    assert task is not None
    params = factory.calculate_production_parameters(task, factory.module_states["refining_001"])
    assert params["expected_yield"] <= task.quantity


def test_reserve_is_not_treated_as_available_energy():
    factory = _factory()
    factory.energy_system.solar_capacity_kw = 0.0
    factory.energy_system.battery_charge_kwh = factory.energy_system.battery_capacity_kwh * 0.2
    task = factory.create_production_task(ResourceType.IRON_ORE, 10, priority=1)
    assert task is not None
    for _ in range(2):
        assert factory.process_task(task) is False
    assert task.status == "blocked_energy"
    messages = [entry["message"] for entry in factory.log_entries if "insufficient energy" in entry["message"]]
    assert len(messages) == 1


def test_energy_budget_is_recorded():
    factory = _factory()
    budget = factory.energy_budget()
    assert budget["idle_kw"] > budget["average_solar_kw"]
    report = factory.generate_final_report()
    assert report["final_status"]["battery_capacity_kwh"] == 1000
    assert report["final_status"]["idle_kw"] == budget["idle_kw"]


def test_spec_cleanroom_and_profile_and_initial_state_reach_the_engine():
    loader = SpecLoader()
    spec = loader.load_spec("specs/default.spec")
    modules = loader.create_module_specs(spec)
    assert modules["cleanroom"].cleanroom_capable not in (None, False, True)

    winter = loader.create_config(loader.load_spec("specs/energy_focused.json"), "winter")
    assert winter["ambient_temperature"] == 5
    assert winter["_profile_subsystem_data"]["energy_optimizer"]["grid_weight"] == 0.3

    from factory_builder import create_factory_from_spec

    built = create_factory_from_spec("specs/minimal.spec")
    engine = built._ensure_engine()
    assert engine.module_states["mining_001"].spec.max_throughput == 20.0
    assert set(state.module_type for state in engine.module_states.values()) == {
        "mining",
        "refining",
        "electronics",
        "assembly",
    }
    assert engine.energy_system.battery_charge_kwh == 500


def test_modular_report_has_the_engine_clock():
    from modular_factory_adapter import ModularFactory

    factory = ModularFactory({"initial_solar_capacity_kw": 50, "enable_weather": False})
    result = factory.run_simulation(max_hours=0.2, time_step=0.1)
    assert result["final_status"]["time"] == result["simulation_time"]
    assert result["final_status"]["time"] > 0
    assert result["final_status"]["battery_capacity_kwh"] == factory.engine.energy_system.battery_capacity_kwh


def test_panel_efficiency_scales_generation_around_the_rated_value():
    factory = _factory()
    rated = factory.energy_system.calculate_solar_generation(12, 1)
    factory.config["solar_panel_efficiency"] = 0.44
    assert factory.energy_system.calculate_solar_generation(12, 1) == pytest.approx(rated * 2)


def test_minimal_spec_targets_exist_on_its_own_catalog():
    loader = SpecLoader()
    spec = loader.load_spec("specs/minimal.spec")
    enum = loader.create_resource_enum(spec)
    recipes = loader.create_recipes(spec, enum)
    factory = Factory(
        loader.create_config(spec),
        spec_dict={"target_modules": spec.target_modules, "initial_state": spec.initial_state},
        resource_enum=enum,
    )
    factory.recipes = recipes
    names = [target.value for target in factory.replication_targets()]
    assert names == [
        "mining_module",
        "refining_module",
        "electronics_module",
        "assembly_module",
        "power_module",
    ]


def test_experimental_profile_installs_the_named_subsystems():
    from factory_builder import create_factory_from_spec

    built = create_factory_from_spec("specs/default.spec", profile="experimental")
    transport = built.orchestrator.subsystems["transport"]
    energy = built.orchestrator.subsystems["energy"]
    assert type(transport).__name__ == "GeneticRoutingTransport"
    assert type(energy).__name__ == "SmartGridEnergySystem"


def test_a_large_order_covers_every_unit_not_one_batch():
    factory = _factory()
    recipe = factory._recipe_for(ResourceType.STEEL)
    task = Task("steel", 1, ResourceType.STEEL, 200, recipe)
    params = factory.calculate_production_parameters(task, factory.module_states["refining_001"])
    assert params["expected_yield"] > 50
    assert params["process_time"] > 20


def test_an_open_batch_is_not_promised_twice():
    factory = _factory()
    recipe = factory._recipe_for(ResourceType.STEEL)
    existing = Task("steel", 1, ResourceType.STEEL, 10, recipe)
    factory.task_queue.append((1, existing.task_id, existing))
    covered, left = factory._cover_open_task(ResourceType.STEEL, 8)
    assert covered is existing and left == 0
    again, remainder = factory._cover_open_task(ResourceType.STEEL, 8)
    assert again is existing and remainder == 6
    empty, rest = factory._cover_open_task(ResourceType.STEEL, 1)
    assert empty is None and rest == 1


def test_a_finished_package_is_not_rebuilt():
    factory = _factory()
    factory.software_system.develop_software(ResourceType.PLC_PROGRAM, 1.0)
    factory.create_production_task(ResourceType.ROBOT_FIRMWARE, 1)
    factory.create_production_task(ResourceType.SCADA_SYSTEM, 1)
    plc = [task for _priority, _task_id, task in factory.task_queue if task.output == ResourceType.PLC_PROGRAM]
    assert plc == []


def test_a_short_bin_orders_the_missing_input():
    factory = _factory()
    factory.config["enable_transport_time"] = False
    recipe = factory._recipe_for(ResourceType.STEEL)
    task = Task("steel", 1, ResourceType.STEEL, 10, recipe)
    assert factory.process_task(task) is False
    assert task.status == "blocked_dependencies"
    assert any(item.output == ResourceType.IRON_ORE for _p, _i, item in factory.task_queue)


def test_the_roof_is_dark_at_night_and_weather_holds_for_the_hour():
    factory = _factory()
    thermal = factory.thermal_system
    thermal.daylight = 0
    night = thermal.calculate_cooling_requirement(0)
    thermal.daylight = 1
    day = thermal.calculate_cooling_requirement(0)
    assert day > night
    factory.config["enable_weather"] = True
    first = factory.energy_system.calculate_solar_generation(12, 40)
    second = factory.energy_system.calculate_solar_generation(12, 40)
    assert first == second


def test_recipe_premium_is_collected_after_the_machine_starts():
    factory = _factory()
    factory.energy_system.solar_capacity_kw = 0.0
    factory.energy_system.battery_capacity_kwh = 1000
    factory.energy_system.battery_charge_kwh = 900
    recipe = Recipe(ResourceType.SILICON_ORE, 1, {}, 800, 0.1, "mining")
    task = Task("ore", 1, ResourceType.SILICON_ORE, 1, recipe)
    assert factory.process_task(task) is True
    assert task.energy_shortfall > 0
    before = task.energy_shortfall
    factory.config["enable_thermal_management"] = False
    factory.simulate_step(0.1)
    assert task.energy_shortfall < before


def test_a_thermal_module_adds_cooling_capacity():
    factory = _factory()
    before = factory.thermal_system.cooling_capacity
    recipe = factory._recipe_for(ResourceType.THERMAL_MODULE)
    task = Task("thermal", 1, ResourceType.THERMAL_MODULE, 1, recipe)
    task.actual_output = 1
    task.waste_generated = {}
    task.assigned_module = "assembly_001"
    task.status = "awaiting_storage"
    factory.active_tasks[task.task_id] = task
    assert factory._deposit_output(task) is True
    assert factory.thermal_system.cooling_capacity == before + 2000


def test_checkpoint_restores_the_task_queue(tmp_path):
    factory = _factory()
    factory.create_production_task(ResourceType.IRON_ORE, 3)
    path = tmp_path / "plant.json"
    factory.save_checkpoint(str(path))
    restored = _factory()
    restored.task_queue.clear()
    restored.load_checkpoint(str(path))
    assert any(task.output == ResourceType.IRON_ORE for _p, _i, task in restored.task_queue)


def test_modular_snapshot_restores_the_engine_queue(tmp_path):
    from modular_factory_adapter import ModularFactory

    modular = ModularFactory({"enable_weather": False})
    engine = modular._ensure_engine()
    engine.create_production_task(ResourceType.IRON_ORE, 2)
    path = tmp_path / "modular.json"
    modular.save_state(str(path))
    other = ModularFactory({"enable_weather": False})
    other.load_state(str(path))
    queued = [task.output for _p, _i, task in other.engine.task_queue]
    assert ResourceType.IRON_ORE in queued
    other._targets_queued = True
    other.run_simulation(max_hours=0.1, time_step=0.1)
    energy = other.orchestrator.subsystems["energy"]
    assert energy.metrics["battery_charge"] == other.engine.energy_system.battery_charge_kwh


def test_spec_panels_add_the_same_kilowatts_as_a_deposited_panel():
    from factory_builder import create_factory_from_spec

    built = create_factory_from_spec("specs/minimal.spec")
    engine = built._ensure_engine()
    assert engine.energy_system.solar_capacity_kw == pytest.approx(200 + 20 * 0.2)


def test_a_chain_reaches_a_copy_module_and_a_click_pins_it():
    from factory_shell import chains_from_recipes

    lanes = dict(chains_from_recipes())
    assert any(step.endswith("_module") for step in lanes["Silicon"])
    assert "pure_silicon" in lanes["Silicon"]
    assert any(step.endswith("_module") for step in lanes["Software"])


def test_shell_names_the_order_and_the_energy_budget():
    from factory_console import build_readout
    from factory_shell import closure_sentence, explain, stage_board

    readout = build_readout(
        {
            "final_status": {"time": 1, "completed_tasks": 1, "modules": {}},
            "completed_tasks": [
                {
                    "task_id": "task_00001_ceramic",
                    "output": "ceramic",
                    "quantity": 0.002,
                    "actual_output": 2.1,
                    "completion_time": 1,
                }
            ],
            "log_entries": [],
            "metrics": {},
        }
    )
    text = explain(stage_board(readout)[2])
    assert "order 0.002" in text
    assert "made 2.1" in text
    stalled = build_readout(
        {
            "final_status": {
                "time": 1,
                "completed_tasks": 0,
                "modules": {"mining": 1},
                "idle_kw": 400,
                "average_solar_kw": 33,
            },
            "completed_tasks": [],
            "log_entries": [
                {"timestamp": 1, "level": "INFO", "message": "Task t blocked - insufficient energy"}
            ],
            "metrics": {"time": [1], "battery_charge": [200], "tasks_completed": [0], "blocked_tasks": [1], "waste_generated": [0]},
        }
    )
    stalled["energy_budget"] = {"idle_kw": 400, "average_solar_kw": 33}
    sentence = closure_sentence(stalled)
    assert "Idle draw is 400 kW" in sentence
    assert "average solar is 33 kW" in sentence
    named = dict(stalled)
    named["notes"] = [
        {"hour": 1, "message": "Task task_00443_copper_wire blocked - insufficient energy"}
    ]
    named_sentence = closure_sentence(named)
    assert "copper wire is blocked: insufficient energy" in named_sentence
    assert "It is blocked" not in named_sentence
