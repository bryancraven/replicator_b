# Self-replicating factory: what the code models, and how to improve it

This note is for someone reading the repository. It separates claims in the older docs from what the Python actually does, records the mechanisms that are computed today, and lays out a phased way to improve the model. Numbers that come from README, CLAUDE.md, or the IMPROVEMENTS and audit notes are labeled as documented claims. Numbers produced for this note name the command that produced them.

A full run until replication is not part of the evidence below. `Factory.run_simulation` defaults to 10,000 simulated hours at a 0.1 hour step, with a one-hour wall-clock guard. Conclusions about behavior come from control flow and from the tests under `tests/`.

The packages in the improvement plan are implemented in this tree. `factory_console.py` only reads `factory_simulation_log.json`. It does not import `Factory`. Where an older paragraph below and the code disagree, trust this section and the tests.

## Current behavior

Counted by importing `self_replicating_factory_sim`: `ResourceType` has 138 members, `RECIPES` has 138 entries, and `MODULE_SPECS` has 14 types. `Factory.replication_targets` asks for 16 module products unless a spec supplies `target_modules`. Every resource name is either a recipe output or a recipe input. That includes `HYDROCHLORIC_ACID`, `SODIUM_HYDROXIDE`, `SILICONE`, `DAMPER`, `PRINTER_HEAD_3D`, and `FURNACE_ELEMENT`.

`ModularFactory.run_simulation` builds a `Factory`, queues those targets, and calls `Factory.simulate_step`. Registered subsystems still receive `update`. The loop stops when `Factory.replication_complete` is true or when `max_hours` is reached. It prints `MODULAR FACTORY SIMULATION`. It does not print the built-in replication banner. `create_factory_from_spec` stores the spec's recipes on the modular factory, and the engine looks them up before the built-in catalog. `ModularFactoryBridge` replaces `Factory.simulate_step`. The wrapper does not advance the same transport queue a second time.

On the built-in engine, with capacity limits on, a task's energy bill is the larger of the module's power times time and `recipe.energy_kwh` scaled by quantity. The battery pays what it can discharge at the start. Later steps bill the unpaid draw. `enable_transport_time` decides whether inputs wait for a haul. A haul larger than one AGV is split into loads the fleet can carry. A job heavier than every vehicle is set aside so it does not block the queue. Job ids come from a counter. Finished job ids stay in `completed_transport_ids` after the job list is trimmed. AGV charge is 10% per hour of elapsed time and does not go below zero. A conveyor takes a small load only when the haul is within `conveyor_length_m`. Finished output is posted into storage. It does not create a second haul.

The warehouse accepts a material whose storage temperature is within 20 °C of 25 °C. That lets organic solvent sit beside ore. `run_simulation` checks replication and permanent stalls after every step. A task waiting on energy, a module, heat, or a haul is not a permanent stall. `save_checkpoint` stores the waste inventory. The modular report's `event_history` is a list of plain dicts.

A later realism pass, locked in by `tests/unit/test_realism.py`, adds six groups of behavior:

- Materials: steel and plastic use physical densities, a tracked ore deposit can run out, and a lower ore grade cuts the mined batch.
- Energy: the battery's 0.5C limit is per hour of the call, and a hotter ambient trims the flat solar day.
- Logistics: power and control sit on the layout, a heavier AGV load costs more battery, and a crowded floor slows the trip.
- Equipment: failure odds follow an exponential hazard capped at 1, a hot module yields less, and maintenance without a steel spare restores less efficiency.
- Environment: a waste pile trims yield, a hotter day asks for more cooling, and a hotter module turns more of its power into heat.
- A copy: a power module adds battery capacity, a transport module adds an AGV, and `replication_manifest` reports modules, solar, battery, and fleet.

Panels are washed after 30 days of soiling. A low AGV battery slows that vehicle. A checkpoint keeps ore reserves, ore grade, panel age, soiling, and AGV charge. A cleanroom-capable module opens a room if its record is missing. Material efficiency in the final report is finished output divided by finished output plus waste. Hourly metrics include soiling days and AGV count.

A local run of `python3 -m pytest tests -q --tb=no -p no:cacheprovider --override-ini="addopts="` reported `204 passed`. Coverage was not measured.

The yard console is the clickable readout. `python3 factory_console.py` prints the log. `python3 factory_console.py --serve` serves the page on `127.0.0.1:8765`. Circuits, finished outputs, chart points, and notes are buttons. The page reloads the log from `/readout`. It does not step the simulation.

## Documented claims versus the code

| Claim (source) | What the tree does |
| --- | --- |
| "250+ components" and "16 specialized module types" (README, CLAUDE.md, SPEC_FORMAT.md) | `ResourceType` has 138 members. `RECIPES` has 138 entries. `MODULE_SPECS` has 14 types. `Factory.replication_targets` asks for 16 module products unless a spec supplies `target_modules`. |
| Autonomous replication takes 800–1200 days and 2–3× the resources of a simplified model (README, CLAUDE.md) | Documented claim. No command in this repository prints that range. The run stops when each requested module product has a completed task, when the queue is empty and only blocked tasks remain, or when time or the wall clock runs out. It does not compare itself to another model. |
| "79 tests, 71% pass rate, 20% coverage" (README, CLAUDE.md, IMPROVEMENTS_SUMMARY.md) and "114 tests, 93% pass rate, 35% coverage" (IMPROVEMENTS_COMPLETED.md) | Documented claims. They disagree with each other. A later local run reported `204 passed`. Coverage was not measured here. |
| The main simulation has no external dependencies (README, requirements.txt, CLAUDE.md) | `Factory.__init__` imports `config_validation.validate_config`, which imports pydantic. A process without pydantic cannot construct `Factory`. PyYAML is required for `.spec` and `.yaml` files. The step loop itself uses the standard library. |
| Logging replaced every `print` (IMPROVEMENTS.md) | `Factory.run_simulation` still prints the banner, progress, and the final report. |
| Dynamic subsystems are completed and every subsystem is configurable from a spec (README future list, CLAUDE.md) | Partial. With `--spec` and without `--modular`, `main` passes a `subsystem_data` key into `Factory`. `Factory.__init__` calls `SubsystemFactory.create_waste_stream`, `create_software_system`, and `create_storage_system`, which return `DynamicWasteStream`, `DynamicSoftwareProductionSystem`, and `DynamicStorageSystem`. Transport and thermal stay the built-in classes. |
| The modular factory runs the same production model (README, CLAUDE.md) | `ModularFactory.run_simulation` steps a `Factory` and also ticks registered subsystems. Completion follows `Factory.replication_complete`. |
| "All 19" audit items are done, including splitting the large file and raising coverage to 80% (IMPROVEMENTS_COMPLETED.md, CODE_QUALITY_AUDIT.md) | The production engine is still `self_replicating_factory_sim.py`. Coverage is not reproduced in this note. `Factory.save_checkpoint` writes time, energy, inventory, waste, module flags, and completed counts. It does not write the task queues or the AGV fleet. |
| No cycle detection (CLAUDE.md) | `Factory.create_production_task` raises `CircularDependencyError` when a recipe walk repeats a resource. `SpecValidator._check_dependency_cycles` does the same for spec files. |
| Learning improves 5% per 10 similar tasks (CLAUDE.md) | `Factory._apply_learning` applies `learning_curve_factor ** (completed / 10)`. `tests/unit/test_production_semantics.py` checks a later batch is shorter. |

## What a run is

There are two entry paths in `main`:

1. **Built-in factory.** `Factory(config)` then `Factory.run_simulation`. This is the production model: recipes, tasks, modules, energy, transport, waste, cleanrooms, heat, and software.
2. **Modular factory.** `--modular` builds a `ModularFactory`. With `--spec`, `create_factory_from_spec` loads the spec, registers `subsystem_implementations`, and installs that spec's recipes on the engine. Without `--spec`, `main` calls `ModularFactory(config)`. The constructor treats a dict as configuration. The loop steps the production engine.

A spec without `--modular` still drives `Factory`. `SpecLoader` builds a resource enum, recipes, module specs, and a config, including profiles. `SpecValidator` checks names and cycles before that factory is constructed.

"Replication" in `Factory.run_simulation` means one completed task for every module in its hard-coded list of 16, or the spec's `target_modules`. The run starts with one instance of 14 module types already installed (`Factory.initialize_modules`). Power and control are not in that initial set. Finishing a `*_module` task stores the product and adds another `ModuleState`. It does not copy the solar array, the AGV fleet, or the battery. Ores have empty input lists, so mining creates them from nothing.

`tests/unit/test_recipe_coverage.py` checks that every recipe input is also a recipe output. The six names that used to sit on the enum with no recipe now have recipes and a downstream consumer: hydrochloric acid etches silicon, sodium hydroxide feeds aluminum sheet, silicone seals a solar panel, a damper goes on the robotic arm, the printer head goes into the electronics module, and the furnace element goes into the refining module.

## Mechanism study

Labels mean: **computed** (the run changes tasks, stocks, time, or stopping because of it), **simplified** (a real formula or branch exists and is coarse), **described** (named in docs or stored on an object, and not used to advance the run). A mechanism that exists on only one path says so.

### Material recipes and a completed copy

**Computed** on the built-in path. `create_production_task` uses `Factory._recipe_for`, walks inputs, adds a 10% quantity buffer, and enqueues dependencies. `run_simulation` treats its module list as the copy. A second call skips a target that is already finished or already open.

**Simplified.** There is no bill of materials for "one more factory" as a single product. Shared parts are planned again for each target. `parallel_processing_limit` caps how many modules of one type may be busy. `find_available_module` returns the most efficient idle module, and that module stores a single `current_task`.

**Computed** on the modular path as well. `ModularFactory.run_simulation` queues the engine's replication targets. `factory_builder.py` imports `custom_subsystems` so names such as `genetic_routing` register. Custom transport classes still keep their own job dicts. They do not replace `TransportSystem` inside the engine.

### Energy

**Simplified**, built-in path, `EnergySystem`. With `enable_weather`, generation uses latitude, day of year, hour angle, cloud cover, panel age, and a dust term (`calculate_solar_generation`). With the flag off, generation is `capacity_kw * 8 / 24`. The battery starts half full, charges at `battery_efficiency`, refuses to pass 95% of capacity, and will not discharge the last 20%. `get_battery_health` scales that discharge when degradation is on.

`process_task` withdraws what the battery can discharge when a task starts and records that as prepaid energy. `simulate_step` adds solar and subtracts module power, cooling, and transport. Prepaid energy credits the busy module until it is used up. After that, the busy module is billed with the other loads. With capacity limits on, `energy_required` is the larger of that equipment draw and the scaled `recipe.energy_kwh`.

Producing `SOLAR_PANEL` adds `0.2 kW` of solar capacity per unit stored. Producing `POWER_MODULE` adds `50 kW` per unit. `mining_power_multiplier`, `processing_speed_multiplier`, and `assembly_speed_multiplier` change the energy and time calculations.

`EnergySystemWrapper.update` calls `calculate_solar_generation` and `update_battery`.

### Transport

**Simplified**, built-in path, `TransportSystem`. Jobs sit in a heap, then in `active_transports`, then in `completed_transports`. Finished ids are also kept in `completed_transport_ids`. There is no status field on the job. Small quantities can use a conveyor. Larger ones take an AGV if one is idle, charged, and strong enough. A request bigger than `max_payload` is split by `process_task`. Travel time is distance over speed. The layout is a fixed grid (`_generate_layout`) and includes `storage` at `(0, 0)`.

`enable_transport_time` gates the haul. When it is on, inputs stay in storage until the transport jobs finish. When it is off, stocked inputs are consumed at the start. AGV charge rises by 10% per elapsed hour. After maintenance, the vehicle returns to `idle`. A small load uses the conveyor only when the distance is within `conveyor_length_m`.

`TransportSystemWrapper.update` counts jobs that newly appear in `completed_transports`. `schedule_transport` takes `from_module`, `to_module`, `resource`, `quantity`, and `priority`. `ModularFactoryBridge` replaces `Factory.simulate_step` and does not process that same queue again.

### Waste and recycling

**Simplified**, built-in path, `WasteStream` or `DynamicWasteStream`. On task completion, scrap recorded on the task is added to the waste inventory. `Recipe.waste_products` is scaled by the batch and added. A quality rate below `target_quality_rate` adds rework waste. Steel and aluminum sheet also keep most of the quality shortfall as recyclable scrap. Other outputs add a smaller plastic bucket.

`enable_waste_recycling` gates `create_production_task`. Recovered mass is added to storage and the waste row is reduced. Finished goods are not taken apart. The recycling module's presence does not change the recovery rates.

`WasteStreamWrapper.update` recycles its own waste object. `ModularFactory._process_update_results` adds that recovered mass to the modular storage bin.

### Cleanroom and contamination

**Simplified**, built-in path, `CleanRoomEnvironment`. Only the cleanroom module spec sets `cleanroom_capable` (class 10), so only that module gets an environment at startup. `enable_contamination` is not read. If the recipe names a class, a worse (numerically larger) room rejects the task, and `calculate_yield_impact` scales yield from a particle count. The count rises with activity and is reset by `perform_cleaning` on a weekly check. The class table is a lookup, not a particle-transport model. The config key `cleanroom_class` is not what the room is built from.

`CleanroomWrapper.update` calls `update_contamination` with one argument. The method requires `(activity_level, time_hours)`.

### Thermal

**Simplified**, built-in path, `ThermalManagementSystem`. Heat is 80% of each module's electrical draw, plus `factory_area_m2 * 0.1` kW. Cooling power is that heat divided by a COP that moves slightly with the ambient-to-22 °C gap. If required cooling exceeds `cooling_capacity` (10,000 kW), the task is marked `blocked_thermal`. `enable_thermal_management` is not read, so the check always runs. The step always adds cooling power to the energy bill.

`ModuleState.temperature` stays at 22 °C, so the throughput derating for temperature does not move. `find_available_module` also runs the plant heat check on each candidate alone. `ThermalSystemWrapper` calls `calculate_cooling_required`, while the method is `calculate_cooling_requirement`, and it builds a config without `factory_area_m2`.

### Software production

**Simplified**, built-in path, `SoftwareProductionSystem`, and on a spec-built factory, `DynamicSoftwareProductionSystem`. Four outputs have recipes: PLC program, robot firmware, AI model, SCADA. Three of those set `software_required`. Other recipes that need software list it as a normal input.

On completion, `develop_software` stores a version and a bug rate that falls with accumulated hours, then keeps 10% of that rate. The producing module stores that version, and its throughput is multiplied by `1 - bug_rate`. `calculate_production_parameters` applies software reliability when the module already has a version or the recipe sets `software_required`. `calculate_software_reliability` returns 1.0 for an unknown type, and 0.95 when the type is known and no package is stored.

`DynamicSoftwareProductionSystem.calculate_software_reliability` uses the same rule. `enable_software_production` gates that path. The modular software wrapper develops each package once. Its library key is `{name}_{version}`.

### Quality, degradation, and maintenance

**Simplified**, built-in path. With `enable_quality_control`, yield is base quality times efficiency times contamination impact, times a narrow Gaussian draw, clamped to [0.5, 1]. A rate below `target_quality_rate` adds rework waste. With the flag off, the batch yield is the batch size.

With `enable_degradation`, `ModuleState.update_condition` accumulates hours, rolls a failure against `mtbf_hours`, and multiplies efficiency by the spec's degradation rate. The maintenance interval is the smaller of the module spec and `maintenance_interval_hours`. The caller sets `is_failed` or, when `enable_maintenance` is on, `schedule_maintenance` holds the module for 8 hours. Maintenance clears the flag and raises efficiency by 10% up to 1. When `redundancy_factor` is above 1 and no healthy module of that type remains, `_ensure_spare` adds one. `is_failed` is not cleared by maintenance. Module temperature moves off 22 °C with power draw, and throughput is derated when that gap exceeds 5 °C.

### Task scheduling and stopping

**Computed**, built-in path. `Task.status` is a plain string. Observed values are `queued`, `active`, `completed`, `blocked_dependencies`, `blocked_module`, `blocked_constraints`, `blocked_thermal`, `blocked_energy`, `blocked_resources`, `awaiting_transport`, and `awaiting_storage`. `simulate_step` starts at most five tasks per 0.1 h. Dependency checks use `completed_task_ids`. `check_blocked_tasks` runs about once an hour. Dependency and resource blocks retry when a task finishes or inventory changes. Energy, module, thermal, and transport blocks retry on that hourly poll.

If storage rejects the output, the task stays in `active_tasks` with status `awaiting_storage` and is deposited on a later step. The module's `current_task` is cleared either way.

`run_simulation` stops on the step where every replication target has been stored, or when `_permanently_stuck` is true. The modular loop steps the same engine, so it uses that task heap and the same stop rule, and it also stops at `max_hours`.

### Feature flags the built-in step reads

The built-in step reads `enable_capacity_limits`, `enable_quality_control`, `enable_transport_time`, `enable_contamination`, `enable_thermal_management`, `enable_software_production`, `enable_waste_recycling`, `enable_degradation`, `enable_maintenance`, `enable_storage_limits`, `enable_batch_processing`, `enable_weather`, `parallel_processing_limit`, `processing_speed_multiplier`, `assembly_speed_multiplier`, `mining_power_multiplier`, `redundancy_factor`, `target_quality_rate`, `learning_curve_factor`, and `maintenance_interval_hours`.

`cleanroom_class` in the config is not what builds a room. A room is created from the module spec's `cleanroom_capable`.

## State machines

Duty is implicit.

- A task's state is the string `Task.status`, plus which of `task_queue`, `active_tasks`, `blocked_tasks`, and `completed_tasks` holds it. A full store leaves the task in `active_tasks` with status `awaiting_storage`.
- An AGV's state is the string in its dict: `idle`, `transporting`, `charging`, `maintenance`. Maintenance ends when `maintenance_end_time` is reached, and the vehicle returns to `idle`.
- A module's duty is the pair `is_failed` and `is_in_maintenance` plus whether `current_task` is set. `update_condition` returns the strings `OPERATIONAL`, `FAILED`, and `MAINTENANCE_REQUIRED`, and the caller writes the flags.
- A transport job's state is which collection contains it.

`state_machines.py` is not part of this tree. Making those graphs explicit, including an exit from AGV maintenance and a waiting state for a full store, is package 1A below.

## Readouts

`Factory.run_simulation` prints a banner and a fixed progress block. `generate_final_report` prints totals and writes `factory_simulation_log.json` (time, module counts, waste, transport, software, metric series, the last 100 completed tasks, the last 1,000 log lines). `analyze_factory_sim.py` draws a matplotlib dashboard from that file when matplotlib is installed.

`factory_console.py` is a second view of the same JSON.

- `python3 factory_console.py` prints hours, task counts, ready modules, the latest finished outputs, and recent blocked or warning lines.
- `python3 factory_console.py --serve` serves a page on `127.0.0.1:8765`. Circuits, finished outputs, chart points, and block lines are buttons. Arrow keys move the circuit selection. `/readout` returns the same structure as the page.

`tests/unit/test_factory_console.py` builds a readout from a log-shaped dict, prints it through `main`, and GETs the page and `/readout` from `make_server`.

## Prior work, judged from the tree

### Spec system

**Done** for loading. `SpecLoader.load_spec` reads JSON and YAML, merges a parent spec, caps file size and inheritance depth, and rejects paths outside the working tree, the specs directory, and `/tmp`. `SpecValidator.validate` checks resource names and runs a cycle search. `create_config` applies a named profile.

**Partial** as a factory definition. A spec changes the built-in factory only through `main` without `--modular`. `create_factory_from_spec` returns a `ModularFactory` that does not install the spec's recipes into `Factory`. `specs/default.spec` is its own catalog. It is not generated from `RECIPES`. Several tests under `tests/unit/test_spec_loader.py` and `tests/integration/` fail while the loader refuses pytest's temp directory, which on this run was outside the three allowed prefixes. That is a captured failure, not a pass-rate claim.

### Modular framework and custom subsystems

**Partial.** `modular_framework.py` has an event bus, an orchestrator, update strategies, and a class registry. `SubsystemBase` does not implement `update`, so constructing it raises `TypeError`. The unit tests that do so fail for that reason.

Wrappers in `modular_factory_adapter.py` call methods the legacy classes do not have (`generate_solar_energy`, `calculate_cooling_required`, a one-argument `update_contamination`, `pkg["reliability"]`, `simulation_step`). `factory_builder.py` comments that it imports `custom_subsystems` and does not. Genetic routing and the other custom classes register only when that module is imported. Their `update` methods shuffle internal dicts and publish events. They do not advance `Factory` tasks.

`ModularFactory._check_completion` returns `False`.

### Dynamic subsystems

**Partial.** `dynamic_subsystems.py` covers waste, software, and storage. With `--spec` and without `--modular`, `main` always passes a dict that contains a `subsystem_data` key. `Factory.__init__` then constructs `SubsystemFactory` and calls `create_waste_stream`, `create_software_system`, and `create_storage_system`. Those methods return `DynamicWasteStream`, `DynamicSoftwareProductionSystem`, and `DynamicStorageSystem`. Transport stays `TransportSystem` and thermal stays `ThermalManagementSystem`. `DynamicSoftwareProductionSystem.calculate_software_reliability` matches the built-in rule. Depositing a software product stores the version on the producing module.

### Tests and config validation

**Partial, and real.** `config_validation.py` is a pydantic model used by every `Factory` construction. `performance_utils.py` has a profiler and a cache used by its own tests. `Factory.simulate_step` does not call that profiler.

The local pytest command above reported 147 passed. Older pass-rate and coverage sentences are documented claims, not this run. `.github/workflows/test.yml` exists. `.github/workflows/docs.yml` runs `sphinx-build`. `docs/conf.py` does not call `run_simulation`.

### IMPROVEMENTS notes, migration guide, and the audit

**Partial and, in places, contradicted.**

- Exception types, event-bus bounds, spec size limits, safe YAML, and the wall-clock timeout are in the code (`exceptions.py`, `EventBus`, `SpecLoader`, `Factory.run_simulation`). `tests/unit/test_exceptions.py` references `TaskBlockedError` without importing it, so those two tests fail even though the class exists in `exceptions.py`.
- IMPROVEMENTS.md marks "replace print with logging" done. `run_simulation` still prints.
- IMPROVEMENTS_COMPLETED.md marks file splitting and an 80% coverage target done. The engine is one module, and this note does not report a coverage figure.
- CODE_QUALITY_AUDIT.md shows checkpoint helpers as a sketch and then checks the item off. `ModularFactory.save_state` / `load_state` write JSON for the modular object. `Factory` has no checkpoint, and `run_simulation` does not resume.
- MIGRATION_GUIDE.md describes moving waste, software, and storage onto the dynamic classes. That matches `Factory.__init__` for those three only.

## README future list

| Item | Status |
| --- | --- |
| Dynamic subsystems | Partial. Three of the built-in systems can follow a spec. Transport, thermal, cleanroom, and energy do not. |
| Async/await | Described. `UpdateStrategy.PARALLEL` uses `ThreadPoolExecutor` in `SubsystemOrchestrator`. Nothing in the step loop is `async`. |
| SQLite | Absent. |
| Checkpointing | Partial. JSON save/load on `ModularFactory` only. |
| Sphinx API docs | Described. The docs workflow is a placeholder. |
| Performance profiling | Partial. `performance_utils.py` exists and is not called from `simulate_step`. |
| Plugin entry points | Absent. Registration is an import side effect. `pyproject.toml` exposes console scripts, not a subsystem entry-point group. |
| Spatial layout | Simplified. A static grid in `TransportSystem._generate_layout`. |
| Economic modeling | Absent. |
| Learning curves | Described. The factor is configuration only. |
| Fault tolerance | Simplified. Failures and maintenance exist. `redundancy_factor` is unused. No standby module. |
| Network effects | Absent. |
| Multi-factory | Absent. |
| Spec optimization | Absent. |
| Clickable readout | Present as `factory_console.py`. It views a finished log. It does not step the simulation. |

## Performance

The hot path is pure CPython. From control flow, each log line calls `calculate_module_heat` across every module, recipe lookup scans `RECIPES`, and `process_task` rebuilds the completed-id list for every dependency. `check_blocked_tasks` requeues resource blocks every hour even when nothing has finished. No elapsed-time number is claimed here. A profile command is not part of this tree.

## Limits of this assessment

The study followed call sites. Where a class exists and `run_simulation` never reaches it, the class is described or simplified, even when the docstring sounds complete. Custom subsystems were read at `update`.

No replication was run to the 10,000 hour cap, so this note does not publish a replication time. The pytest line above is one local run with the dev dependencies installed (`pytest`, `pydantic`, `pyyaml`). It will move if those packages are missing. The override drops the coverage addopts in `pyproject.toml`, because `pytest-cov` was not installed for that run.

The older README, CLAUDE.md, and IMPROVEMENTS files were left as they are. This note is the correction.

## Improvement plan

Work is ordered. A package names the gap it closes, the files it may edit, and a check a later reader can run. Packages in one parallel band do not share files. The built-in engine stays one owner at a time because almost every scheduling change touches `self_replicating_factory_sim.py`.

### Phase 0 — viewer, done

- Gap: `Factory.run_simulation` prints a fixed banner, and `analyze_factory_sim.py` needs matplotlib. There was no clickable readout of `factory_simulation_log.json`.
- Files: `factory_console.py`, `tests/unit/test_factory_console.py`.
- Done when: `python3 -m pytest tests/unit/test_factory_console.py tests/unit/test_recipe_coverage.py -q --override-ini="addopts="` passes. The console does not import `Factory`.

### Phase 1 — one operable copy

Depends on phase 0 only as a place to look at logs. The engine work does not edit the console.

**Package 1A. Production semantics in the engine.** One worker.

- Gap: five consumed resources and five requested modules have no recipe; transport does not gate stock; solar capacity and the AGV fleet ignore products; duplicate dependency tasks; dead flags listed above; AGV maintenance never returns to idle; a full store drops a finished task; energy is withdrawn at task start and again every step; recycling does not enter storage; `learning_curve_factor` is unused.
- Files: `self_replicating_factory_sim.py`, `tests/unit/test_recipe_coverage.py` (update the guard when the gap is actually closed).
- Done when: every recipe input has a recipe; a task does not consume an input until its transport job has finished; completing a power module or a solar panel increases `EnergySystem.solar_capacity_kw`; an AGV in maintenance returns to idle; a finished task that does not fit in storage is retried without a second production; busy-module energy is withdrawn once; recovered scrap is visible in storage; `learning_curve_factor` changes a later batch's process time. Tests drive `Factory` methods on a short horizon. They do not run 10,000 hours.

**Package 1B. Spec catalogs.** Parallel with 1A.

- Gap: `specs/default.spec` and `specs/minimal.spec` are not the built-in recipe list.
- Files: `specs/default.spec`, `specs/minimal.spec`, `specs/default_recipes.yaml`.
- Done when: every input in those files is a resource with a recipe, or the spec metadata says the name is unused.

**Package 1C. Diagrams follow the recipe list.** Parallel with 1A and 1B.

- Gap: `visualize_factory_system.py` carries its own resource enum.
- Files: `visualize_factory_system.py`, `analyze_factory_sim.py`.
- Done when: the visualizer imports `ResourceType` and `RECIPES`, and a unit test fails if a recipe output is missing from the level map.

### Phase 2 — modular path runs the same model

Depends on 1A.

**Package 2A. Wrappers and one runner.**

- Gap: wrapper methods do not match the legacy classes; `_check_completion` never stops on replication; `--modular` does not build tasks; `ModularFactory(config_dict)` treats the dict as an orchestrator.
- Files: `modular_factory_adapter.py`, `tests/unit/test_modular_adapter_contracts.py` (new).
- Done when: a 0.2 hour `ModularFactory` run does not raise `AttributeError`, and either the loop delegates to `Factory.simulate_step` or it refuses to print a replication banner. The test calls `run_simulation`.

**Package 2B. Registry.** Parallel with 2A.

- Gap: `factory_builder.py` does not import `custom_subsystems`. `SubsystemBase` cannot be constructed. `MockSubsystem` requires a name the registry does not pass.
- Files: `factory_builder.py`, `modular_framework.py`, `tests/unit/test_factory_builder_registry.py` (new).
- Done when: importing `factory_builder` registers `genetic_routing`, and `validate_spec_subsystems` on `specs/genetic_optimized.json` returns true.

### Phase 3 — operations around the run

**Package 3A. Factory checkpoint.** After 1A, same engine file, so not beside 1A.

- Gap: `Factory` cannot resume.
- Files: `self_replicating_factory_sim.py`, `tests/unit/test_checkpoint.py` (new).
- Done when: save and load round-trip time, task status, module flags, storage, and battery. A test loads a copy and steps once.

**Package 3B. SQLite history.** Parallel with 3A.

- Gap: the in-memory log trims to a fixed cap.
- Files: `run_log.py` (new), `tests/unit/test_run_log.py` (new).
- Done when: the logger appends a metric row with the standard-library `sqlite3` and does not import `Factory`. The test reads the row back.

**Package 3C. Sphinx.** Parallel with 3A and 3B.

- Gap: API docs are a workflow echo.
- Files: `docs/conf.py`, `docs/index.rst`, `.github/workflows/docs.yml`.
- Done when: the workflow runs `sphinx-build` and that build does not call `run_simulation`.

**Package 3D. Live console.** Parallel with 3B and 3C. Not with 3A if both would edit the engine. This package stays off the engine.

- Gap: the page shows a finished log and does not step.
- Files: `factory_console.py`, `tests/unit/test_factory_console.py`.
- Done when: the page can refresh `/readout` after an outside process replaces the log file, and a test GETs both routes from `make_server`. The console still does not calculate yields, energy, or recipes.

### Phase 4 — model extensions

Depends on phase 1. Do not start two of them on `self_replicating_factory_sim.py`.

**Package 4A. Engine extensions.** After 3A.

- Gap: `redundancy_factor` is unused. Modules do not prefer a neighbor.
- Files: `self_replicating_factory_sim.py`, `tests/unit/test_recipe_coverage.py`.
- Done when: a failed module type with an idle spare still completes a queued task of that type, and transport distance uses the existing layout.

**Package 4B. Spatial search.** Parallel with 4A.

- Gap: transport distance uses the static grid in `TransportSystem._generate_layout`. There is no search over floor positions.
- Files: `layout_search.py` (new), `tests/unit/test_layout_search.py` (new).
- Done when: given names and flows, the function returns positions whose total Manhattan traffic is less than or equal to the current grid on a fixed example.

**Package 4C. Cost model.** Parallel with 4A and 4B.

- Gap: economic modeling is absent. Recipes carry energy and time, and no price.
- Files: `economics.py` (new), `tests/unit/test_economics.py` (new).
- Done when: a pure function prices a recipe from a rate table supplied by the test.

**Package 4D. Spec search.** Parallel with 4A–4C.

- Gap: spec optimization is absent. Nothing searches a spec for a better numeric setting.
- Files: `spec_search.py` (new), `tests/unit/test_spec_search.py` (new).
- Done when: the search returns the best of a bounded number of trials scored by a caller-supplied function, and it does not call `run_simulation`.

**Package 4E. Multi-factory.** After 4A.

- Gap: multi-factory production is absent. One `Factory` is the whole run.
- Files: `multi_factory.py` (new), `tests/unit/test_multi_factory.py` (new).
- Done when: two `Factory` objects exchange one named shipment through an explicit transfer function.

Async subsystem updates stay out of these packages until 2A has one runner. Adding `async` around a loop that does not wait on I/O will not shrink the heat and logging scans described above.

## Suggested order for a group

1. Keep `test_recipe_coverage` and `test_production_semantics` passing. They check the closed recipe list and the production rules.
2. Start 1A, 1B, and 1C together.
3. After 1A merges, start 2A and 2B together.
4. Start 3B, 3C, and 3D together. Start 3A only when 1A's owner is free.
5. Start 4B, 4C, and 4D together. Hold 4A until phase 3's engine owner is free. Hold 4E until 4A merges.

Each package is sized for one person. The check is a test command, not a status line in another markdown file.
