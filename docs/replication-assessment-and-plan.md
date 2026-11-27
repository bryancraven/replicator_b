# Self-replicating factory: what the code models, and how to improve it

This note is for someone reading the repository. It separates claims in the older docs from what the Python actually does, records the mechanisms that are computed today, and lays out a phased way to improve the model. Numbers that come from README, CLAUDE.md, or the IMPROVEMENTS and audit notes are labeled as documented claims. Numbers produced for this note name the command that produced them.

A full run until replication is not part of the evidence below. The default `run_simulation` limit is 10,000 simulated hours at a 0.1 hour step, with a one-hour wall-clock guard. Conclusions about behavior come from control flow, from the unit tests under `tests/`, and from one bounded profile.

## Documented claims versus the code

| Claim (source) | What the tree does |
| --- | --- |
| "250+ components" and "16 specialized module types" (README, CLAUDE.md, SPEC_FORMAT.md) | `ResourceType` has 138 members. `RECIPES` has 132 entries. `MODULE_SPECS` has 14 types. `DEFAULT_TARGET_MODULES` lists 16 module products. Counted by importing those names from `self_replicating_factory_sim`. |
| Autonomous replication takes 800–1200 days and 2–3× the resources of a simplified model (README, CLAUDE.md) | Documented claim. No command in this repository prints that range. `Factory.run_simulation` stops when each target module has one completed task, when the queue is empty and only blocked tasks remain, or when time or the wall clock runs out. It does not compare itself to a simplified model. |
| "79 tests, 71% pass rate, 20% coverage" (README, CLAUDE.md, IMPROVEMENTS_SUMMARY.md) and "114 tests, 93% pass rate, 35% coverage" (IMPROVEMENTS_COMPLETED.md) | Documented claims. They disagree with each other. A local run of `python3 -m pytest tests -q --tb=no -p no:cacheprovider --override-ini="addopts="` reported `143 passed`. Coverage was not measured here. |
| The main simulation has no external dependencies (README, requirements.txt, CLAUDE.md) | `Factory.__init__` imports `config_validation.validate_config`, which imports pydantic. A process without pydantic cannot construct `Factory`. PyYAML is required for `.spec` and `.yaml` files. The step loop itself uses the standard library. |
| Logging replaced every `print` (IMPROVEMENTS.md) | `Factory.run_simulation` still prints the banner, progress, and the final report. |
| Dynamic subsystems are completed and every subsystem is configurable from a spec (README future list, CLAUDE.md) | Partial. With `--spec` and without `--modular`, `main` builds a `Factory` and, because it always passes a `subsystem_data` key, uses `DynamicWasteStream`, `DynamicSoftwareProductionSystem`, and `DynamicStorageSystem`. Transport and thermal stay the built-in classes. See `Factory.__init__`. |
| The modular factory runs the same production model (README, CLAUDE.md) | `ModularFactory.run_simulation` advances subsystem `update` methods. `ModularFactory._check_completion` returns `False`, so the loop stops only at `max_hours`. It does not create recipes or tasks. |
| "All 19" audit items are done, including splitting the large file and raising coverage to 80% (IMPROVEMENTS_COMPLETED.md, CODE_QUALITY_AUDIT.md) | The production engine is still `self_replicating_factory_sim.py` (about 3,000 lines). Coverage is not reproduced in this note. Several audit recommendations (checkpointing, entry-point plugins) remain proposals or partial hooks. |
| No cycle detection (CLAUDE.md, referring to requirement calculation) | `Factory.create_production_task` raises `CircularDependencyError` when a recipe walk repeats a resource. `SpecValidator._check_dependency_cycles` does the same for spec files. |
| Learning improves 5% per 10 similar tasks (CLAUDE.md) | `Factory._apply_learning` implements `learning_curve_factor ** (completed / 10)` with the configured factor, default 0.95. |

## What a run is

There are two entry paths in `main`:

1. **Built-in factory.** `Factory(config)` then `Factory.run_simulation`. This is the production model: recipes, tasks, modules, energy, transport, waste, cleanrooms, heat, and software.
2. **Modular factory.** `--modular` builds a `ModularFactory`. With `--spec`, `create_factory_from_spec` loads the spec and swaps registered subsystem classes. Without `--spec`, `main` passes the config through `ConfigManager`. The modular loop ticks subsystems. It does not schedule the recipe graph.

A spec without `--modular` still drives `Factory`. `spec_loader.SpecLoader` builds a resource enum, recipes, module specs, and a config, including profiles. `SpecValidator` checks names and cycles before that factory is constructed.

"Replication" in `Factory.run_simulation` means one completed task for every name in `DEFAULT_TARGET_MODULES` (or the spec's `target_modules`). The run starts with one instance of 14 module types already installed (`Factory.initialize_modules`). Power and control are not in that initial set. Finishing a `*_module` task stores the product and adds another `ModuleState`. It does not copy the solar array, the AGV fleet, or the battery. Ores have empty input lists, so mining creates them from nothing.

Six resource names have no recipe and are not inputs of any recipe: `DAMPER`, `FURNACE_ELEMENT`, `HYDROCHLORIC_ACID`, `PRINTER_HEAD_3D`, `SILICONE`, `SODIUM_HYDROXIDE`.

## Mechanism study

Labels mean: **computed** (the run changes tasks, stocks, time, or stopping because of it), **simplified** (a real formula or branch exists and is coarse), **described** (named in docs or stored on an object, and not used to advance the run). A mechanism that exists on only one path says so.

### Material recipes and a completed copy

**Computed** on the built-in path. `recipe_for` indexes `RECIPES`. `Factory.create_production_task` walks inputs, adds a 10% quantity buffer, and enqueues dependencies. `Factory.run_simulation` treats `DEFAULT_TARGET_MODULES` as the copy. `tests/unit/test_state_machines.py::test_every_recipe_input_and_target_module_has_a_recipe` checks that every recipe input and every target module has a recipe.

**Simplified.** There is no bill of materials for "one more factory" as a single product. Shared parts are planned again for each target, so the same component can be queued many times. `parallel_processing_limit` is accepted by config validation and is not read by the scheduler. One module instance holds one task (`ModuleActivity.BUSY`).

**Described** on the modular path. Specs can list resources and recipes. `ModularFactory.run_simulation` does not expand them into tasks. Custom subsystems such as `GeneticRoutingTransport` keep their own job dicts and do not read `RECIPES`.

### Energy

**Simplified**, built-in path, `EnergySystem`. With `enable_weather`, generation uses latitude, day of year, hour angle, cloud cover, panel age, and a dust term (`EnergySystem.calculate_solar_generation`). With the flag off, generation is `capacity_kw * 8 / 24`. The battery starts half full, charges at `battery_efficiency`, refuses to pass 95% of capacity, and will not discharge the last 20%. `get_battery_health` is not called from the step loop.

`Factory.process_task` reserves `energy_required` once. `Factory.simulate_step` adds solar and subtracts idle-module power, cooling (when thermal management is on), and transport power. Modules in `ModuleActivity.BUSY` are left out of that continuous bill so the reservation is not charged again. `tests/unit/test_state_machines.py::test_busy_module_power_is_not_charged_twice` drives that path.

Producing `SOLAR_PANEL` or `POWER_MODULE` does not change `solar_capacity_kw`. The modular `EnergySystemWrapper.update` calls the same solar and battery methods and records metrics. It does not feed the built-in task queue.

`mining_power_multiplier`, `processing_speed_multiplier`, and `assembly_speed_multiplier` are config fields only.

### Transport

**Simplified**, built-in path, `TransportSystem`. Jobs move through `TransportJobStatus`: queued, active, completed (`state_machines.transition`). Small quantities can use a conveyor. Larger ones take an AGV if one is idle with enough battery and load. Travel time is distance over speed. The layout is a fixed grid of module names (`TransportSystem._generate_layout`). The token `"storage"` is not on that grid, so trips to or from storage use a 100 m default.

`enable_transport_time` controls whether that travel time is added to the task's completion. The task still removes inputs from `StorageSystem.current_inventory` when it starts. Transport completion does not deliver stock. AGV charge increases by 0.1 per call of `maintain_agvs` (once per 0.1 h step). After 100 hours of logged transport, an idle or charging vehicle enters `AgvStatus.MAINTENANCE` and returns to idle after `AGV_MAINTENANCE_HOURS` (1 hour). A vehicle that is transporting is left on the job.

The modular transport wrapper calls `process_transport_queue`, `update_active_transports`, and `maintain_agvs` on its own `TransportSystem`. That fleet is not the factory's fleet unless something installs the wrapper into a `Factory`. `ModularFactoryBridge` does that and wraps `simulate_step`.

### Waste and recycling

**Simplified**, built-in path, `WasteStream` or `DynamicWasteStream`. On task completion, `Factory.update_active_tasks` adds `task.waste_generated`. If the recipe sets `waste_products`, those quantities are used. None of the built-in recipes set that field. Otherwise, when quality control is on, the shortfall becomes scrap: most of it for steel and aluminum sheet, a smaller plastic bucket for everything else.

`enable_waste_recycling` gates `process_recycling` during planning. Recovered mass is added to storage. The test `test_recycled_material_is_added_to_storage` uses the live recovery table. Finished goods are not taken apart. The recycling module's presence does not change the recovery rates.

On the modular path, `WasteStreamWrapper.update` recycles whatever is in its own waste object and does not credit a factory storage bin.

### Cleanroom and contamination

**Simplified**, built-in path, `CleanRoomEnvironment`. Only the cleanroom module spec sets `cleanroom_capable` (class 10), so only that module gets an environment at startup. When `enable_contamination` is on and the recipe names a class, a worse (numerically larger) room rejects the task, and `calculate_yield_impact` scales yield from a particle count. The count rises with activity and is reset by `perform_cleaning` on a weekly check. The class table is a lookup, not a particle-transport model. The config key `cleanroom_class` is not what the room is built from.

`CleanroomWrapper` can update rooms it created. The default modular factory does not create those rooms, so the wrapper's loop is empty until `create_cleanroom` is called.

### Thermal

**Simplified**, built-in path, `ThermalManagementSystem`. Heat is 80% of each module's electrical draw, plus `factory_area_m2 * 0.1` kW. Cooling power is that heat divided by a COP that moves slightly with the ambient-to-22 °C gap. If required cooling exceeds `cooling_capacity` (10,000 kW) and `enable_thermal_management` is on, the task becomes `blocked_thermal`. The step adds cooling power to the energy bill only when the flag is on.

`ModuleState.temperature` stays at 22 °C, so the throughput derating for temperature does not move. The modular thermal wrapper calls `calculate_module_heat` and `calculate_cooling_requirement` and emits a limit event. It does not turn factory tasks on or off.

### Software production

**Simplified**, built-in path, `SoftwareProductionSystem`, and on the spec-built factory, `DynamicSoftwareProductionSystem`. Four outputs have recipes: PLC program, robot firmware, AI model, SCADA. Three of those list `software_required`. Module recipes that need software list it as a normal input, so a dependency task is created either way.

On completion, `develop_software` stores a version and a bug rate that falls with accumulated hours, then keeps 10% of that rate. The producing module's `software_version` is set. Later quality math multiplies by `calculate_software_reliability` when quality control and software production are on and the recipe requires software or the module already has a version. Unknown types return 1.0. A known type with no package yet returns 0.95. A stored package returns `1 - bug_rate`. The dynamic class matches that contract (`dynamic_subsystems.DynamicSoftwareProductionSystem.calculate_software_reliability`).

Version strings and compatible-module lists are not checked against the module that later runs the recipe. `enable_software_production` turns the dependency, the reliability term, and `develop_software` off together.

### Quality, degradation, and maintenance

**Simplified**, built-in path. With `enable_quality_control`, yield is base quality times efficiency times contamination impact, times software reliability when that applies, times a narrow Gaussian draw, clamped to [0.5, 1]. `target_quality_rate` is not read. With the flag off, yield is the batch size.

With `enable_degradation`, `ModuleState.update_condition` accumulates hours, rolls a failure against `mtbf_hours`, and multiplies efficiency by the spec's degradation rate. The caller then moves `ModuleActivity` to `FAILED` or, when `enable_maintenance` is on and the interval has elapsed, to `MAINTENANCE` for 8 hours. Maintenance restores the idle state and raises efficiency by 10% up to 1. `redundancy_factor` is not read. There is no spare that takes over a failed module.

`FAILED` has no exit in `MODULE_TRANSITIONS`. That is an explicit absorbing state.

### Task scheduling and stopping

**Computed**, built-in path. Tasks use `TaskStatus` (`state_machines.py`). Legal moves are queued to a blocked reason or to active; active to completed or `awaiting_storage`; each blocked reason back to queued; `awaiting_storage` to completed. `IllegalTransition` rejects anything else. `Factory.simulate_step` starts at most `MAX_TASK_STARTS_PER_STEP` (5) tasks per 0.1 h. Dependency checks use `completed_task_ids`. Resource and dependency blocks are retried after a completion, not on a fixed hourly poll of the whole blocked set. Module, energy, thermal, and constraint blocks are still retried on the hourly check.

If storage rejects the output, the task stays active in `awaiting_storage` until `StorageSystem.add_resource` succeeds (`Factory._deposit_output`). The module is released first, so the work is not repeated.

The modular loop has no task heap. Stopping is the hour limit.

### Feature flags that still do nothing

These keys are validated and stored, and no production branch reads them: `parallel_processing_limit`, `processing_speed_multiplier`, `assembly_speed_multiplier`, `mining_power_multiplier`, `redundancy_factor`, `target_quality_rate`, `maintenance_interval_hours` (each module spec has its own interval), and the top-level `cleanroom_class`.

## State machines

Task progress, AGV duty, module duty, and transport jobs used to be loose strings and a pair of booleans (`is_failed`, `is_in_maintenance`) plus whichever dict the object lived in.

The tables in `state_machines.py` are the legal graph. `ModuleState.set_activity` is the only writer of the duty flags. Two holes in the old graph are closed:

- An AGV whose maintenance hours passed 100 was set to `"maintenance"` and never left. `TransportSystem.maintain_agvs` now returns it to idle after `AGV_MAINTENANCE_HOURS`.
- A finished task whose output did not fit in storage was removed from the active map while its status stayed `"active"`. It now waits in `TaskStatus.AWAITING_STORAGE` and is stored once.

`tests/unit/test_state_machines.py` rejects a queued-to-completed jump, checks the AGV exit, and drives a real `Factory.update_active_tasks` through a full store and a later successful deposit.

## Prior work, judged from the tree

### Spec system

**Done** for loading. `SpecLoader.load_spec` reads JSON and YAML, merges a parent spec, caps file size and inheritance depth, and rejects paths outside the working tree, the specs directory, and the process temp directory. `SpecValidator.validate` checks resource names and runs a cycle search. `create_config` applies a named profile. `tests/unit/test_spec_loader.py` exercises those branches.

**Partial** as a factory definition. A spec changes the built-in factory only through `main` without `--modular`. `create_factory_from_spec` returns a `ModularFactory` that does not install the spec's recipes into `Factory`. `specs/default.spec` is a large catalog of its own. It is not generated from `RECIPES`.

### Modular framework and custom subsystems

**Partial.** `modular_framework.py` has an event bus, an orchestrator, update strategies, and a class registry. `SubsystemBase.update` is a concrete no-op so the base can be constructed. Wrappers in `modular_factory_adapter.py` call methods that exist on the legacy classes (`calculate_solar_generation`, `calculate_cooling_requirement`, `update_contamination(activity, hours)`, bug-rate reliability). `tests/unit/test_modular_adapter_contracts.py` runs a 0.2 hour modular loop and one hybrid `simulate_step`.

`factory_builder.py` imports `custom_subsystems`, which registers genetic routing, swarm transport, SPC, predictive maintenance, the smart grid, the renewable optimizer, and the digital twin. `tests/unit/test_factory_builder_registry.py` checks that import and `specs/genetic_optimized.json`.

Those custom classes are **simplified** stand-ins. Their `update` methods shuffle internal dicts and publish events. They do not advance `Factory` tasks. `DigitalTwinSubsystem` scores canned scenarios. Calling them AI or a plant model overstates the code.

`ModularFactory._check_completion` is still a constant `False`. That is described behavior, not a computed replication stop.

### Dynamic subsystems

**Partial**, not a finished migration. `dynamic_subsystems.py` covers waste, software, and storage, with rates taken from spec data or from the same defaults as the built-in classes. `Factory.__init__` keeps the built-in transport and thermal objects. `calculate_software_reliability` exists on the dynamic software class so a spec-built factory can apply the same yield term. `tests/unit/test_dynamic_software_api.py` checks the 0.95 default and `1 - bug_rate` after `develop_software`.

### Tests and config validation

**Partial, and real.** `config_validation.py` is a pydantic model used by every `Factory` construction. `performance_utils.py` has a profiler and a cache used by its own tests. `Factory.simulate_step` does not call that profiler.

The suite that passed locally is the tests under `tests/` (143 tests). Older pass-rate and coverage sentences in the README and the IMPROVEMENTS notes are documented claims, not this run. `.github/workflows/test.yml` exists. `.github/workflows/docs.yml` installs Sphinx and then echoes a placeholder. There is no `docs/conf.py`.

### IMPROVEMENTS notes, migration guide, and the audit

**Partial and, in places, contradicted.**

- Exception types, event-bus bounds, spec size limits, safe YAML, and the wall-clock timeout are in the code (`exceptions.py`, `EventBus`, `SpecLoader`, `Factory.run_simulation`).
- IMPROVEMENTS.md marks "replace print with logging" done. `run_simulation` still prints.
- IMPROVEMENTS_COMPLETED.md marks file splitting and an 80% coverage target done. The engine is one module, and this note does not report a coverage figure.
- CODE_QUALITY_AUDIT.md shows checkpoint helpers as a sketch and then checks the item off. `ModularFactory.save_state` / `load_state` write JSON for the modular object. `Factory` has no checkpoint, and `run_simulation` does not resume.
- MIGRATION_GUIDE.md describes moving waste, software, and storage onto the dynamic classes. That matches `Factory.__init__` for those three only.
- `docs/archive/DYNAMIC_SUBSYSTEMS_PLAN.md` is an old plan. The dynamic classes exist. The plan's "completed" tone matches the README future-list line, which this note marks partial.

## README future list

The list at the bottom of the README is the right backlog. Status against the code:

| Item | Status |
| --- | --- |
| Dynamic subsystems | Partial. Three of the built-in systems can follow a spec. Transport, thermal, cleanroom, and energy do not. |
| Async/await | Described. `UpdateStrategy.PARALLEL` is a thread pool in the orchestrator. Nothing in the step loop is `async`. |
| SQLite | Absent. |
| Checkpointing | Partial. JSON save/load on `ModularFactory` only. |
| Sphinx API docs | Described. The docs workflow is a placeholder. |
| Performance profiling | Partial. `performance_utils.py` and `benchmarks/step_profile.py` exist. The step loop does not turn the library profiler on. A bounded profile is below. |
| Plugin entry points | Absent. Registration is an import side effect (`SubsystemRegistry.register`). `pyproject.toml` exposes console scripts, not a subsystem entry-point group. |
| Spatial layout | Simplified. A static grid in `TransportSystem._generate_layout`. No search over floor plans. |
| Economic modeling | Absent. |
| Learning curves | Computed on the built-in path by `Factory._apply_learning`. |
| Fault tolerance | Simplified. Failures and maintenance exist. `redundancy_factor` is unused. No standby module. |
| Network effects | Absent. Modules do not prefer a neighbor. |
| Multi-factory | Absent. One `Factory` per process. |
| Spec optimization | Absent. No search over spec files. |

## Performance

The hot path is pure CPython and stays that way so the same source runs wherever Python 3.10+ runs. No native extension and no vendor math library is required for the step loop.

What showed up under `python3 benchmarks/step_profile.py` (2,000 steps after planning one mining module, weather and degradation off), on one workstation, one run: 191 tasks completed, 630 blocked, 2 active, none queued, and the 2,000 steps finished in under a second. The largest shares were `Factory.check_blocked_tasks`, `state_machines.transition`, and `Factory.process_task`. Heat used to be recomputed for every log line. `Factory._cached_heat` computes it once per timestamp. `recipe_for` and `modules_by_type` replace linear scans. `find_available_module` no longer runs a plant-wide thermal solve per candidate. The plant check remains in `process_task`. Resource and dependency blocks are not requeued until some task has completed.

`tests/unit/test_state_machines.py::test_bounded_step_loop_stays_responsive` runs 500 ore steps and fails if they take 15 seconds or more. That ceiling is a hang detector, not a hardware score.

The profile still spends time retrying module and energy blocks. The next gain is a reason-specific wait (do not call `process_task` until a module returns to idle, or until the battery has moved), not a machine-specific build.

## What changed with this assessment

These edits are in the tree so the defects above are not only described.

- Explicit task, AGV, module, and transport-job transitions, including maintenance exit and `awaiting_storage`.
- Recipes for the five components and five module products that the default target list consumed but could not make (`MICROPROCESSOR`, `MEMORY_CHIP`, `POWER_REGULATOR`, `BATTERY_CELL`, `CONVEYOR_SYSTEM`, and the refining, electronics, mechanical, laser, and assembly modules).
- Recycling credits storage. Learning uses `learning_curve_factor`. Busy-module energy is reserved once. The enable flags for capacity, contamination, quality, software, thermal limits, transport delay, and waste recycling are read.
- Modular wrappers call real methods. `ModularFactory` accepts a config dict. `factory_builder` imports `custom_subsystems`. Dynamic software reliability matches the built-in contract.
- Spec loading allows the process temp directory via `tempfile.gettempdir()` and `realpath`, which is what the tests use.
- `SubsystemBase.update` and `MockSubsystem`'s default name so the registry can construct them.

Default runs are not identical to the tree from before these edits: learning shortens later batches, energy is not billed twice, recovered scrap enters storage, and the previously impossible module targets now have recipes.

## Limits of this assessment

The study followed call sites. Where a class exists and `run_simulation` never reaches it, the class is described or simplified, even if the docstring sounds complete. Custom subsystems were read at `update`, not treated as optimizers because of their names.

No replication was run to the 10,000 hour cap, so this note does not publish a replication time. The bounded profile is one scenario on one machine. Wall time will move with the Python version and with how many tasks are blocked. The task counts in that scenario are the stable part.

Several "fixes" are local. Transport still does not move inventory. A finished power module still does not enlarge the solar plant. The modular loop still does not run the recipe graph. Those are the packages below, not leftovers that were forgotten in the same patch.

The older README, CLAUDE.md, and IMPROVEMENTS files were left as they are. This note is the correction. Editing them in the same change would hide the history the table above is judging.

## Improvement plan

Work is ordered. A package names the gap it closes, the files it may edit, and a check that a later reader can run. Packages in one parallel band do not share files. The built-in engine stays one owner at a time because almost every scheduling change touches `self_replicating_factory_sim.py`.

### Phase 0 — done in this tree

Covered above. Done when `python3 -m pytest tests -q --override-ini="addopts="` passes and `test_every_recipe_input_and_target_module_has_a_recipe` is among the tests.

### Phase 1 — one operable copy

Depends on phase 0. Goal: finishing the target list leaves a second set of modules that can run, with energy and logistics that match what was built.

**Package 1A. Production semantics in the engine.** One worker.

- Gap: transport does not gate stock; solar capacity and the AGV fleet ignore products; duplicate dependency tasks; `parallel_processing_limit` is dead; speed multipliers are dead.
- Files: `self_replicating_factory_sim.py`, `tests/unit/test_state_machines.py` (extend, do not fork a second engine test).
- Done when: a task does not consume an input until its transport job is `completed`; completing a power module or a solar panel increases `EnergySystem.solar_capacity_kw`; completing AGV hardware increases the fleet; two targets that need the same part share one dependency task; with `parallel_processing_limit` above 1, two idle modules of the same type can both be `BUSY`; a test factory with weather off shows those effects without a 10,000 hour run.

**Package 1B. Spec catalogs.** Parallel with 1A. No Python edits.

- Gap: `specs/default.spec` and `specs/minimal.spec` are not the built-in recipe list, so a reader cannot tell which catalog they ran.
- Files: `specs/default.spec`, `specs/minimal.spec`, `specs/default_recipes.yaml`.
- Done when: every input in those files is a resource with a recipe, or the spec's metadata says the name is unused. A one-page comment at the top points at `DEFAULT_TARGET_MODULES` as the built-in stop condition.

**Package 1C. Diagrams follow the recipe list.** Parallel with 1A and 1B.

- Gap: `visualize_factory_system.py` carries its own resource enum and will drift from the 132 recipes.
- Files: `visualize_factory_system.py`, `analyze_factory_sim.py`.
- Done when: the visualizer imports `ResourceType` and `RECIPES` (or reads a small exported JSON the engine writes) and a unit test fails if a recipe output is missing from the level map.

### Phase 2 — modular path runs the same model

Depends on 1A, because the modular runner should call the engine rather than reimplement it.

**Package 2A. One runner.** 

- Gap: `ModularFactory._check_completion` never stops on replication, and `--modular` does not build tasks.
- Files: `modular_factory_adapter.py`, `tests/unit/test_modular_adapter_contracts.py`.
- Done when: `ModularFactory.run_simulation` either delegates stepping to `Factory.simulate_step` or documents a hard stop and refuses to print a replication banner. The 0.2 hour contract test still passes. A new test builds a tiny recipe and observes a completed task only if delegation is the chosen design.

**Package 2B. Registry entry points.** Parallel with 2A.

- Gap: plugins require editing an import list.
- Files: `pyproject.toml`, `factory_builder.py`.
- Done when: `SubsystemRegistry` loads a `replicator.subsystems` entry-point group if `importlib.metadata` is available, the current imports still register the built-in names, and `validate_spec_subsystems` on `specs/genetic_optimized.json` still returns true.

### Phase 3 — operations around the run

Depends on phase 2 only for checkpoint format of modular state. The factory checkpoint can start after 1A.

**Package 3A. Factory checkpoint.** 

- Gap: long runs cannot resume. `Factory` has no save.
- Files: `self_replicating_factory_sim.py`, `tests/unit/test_checkpoint.py` (new).
- Done when: `save_checkpoint` / `load_checkpoint` round-trip time, task status enums, module activity, storage, battery, and AGV status. A test saves mid-run, loads into a new `Factory`, steps once, and matches a twin that was not serialized. JSON only. No database.

**Package 3B. SQLite history.** Parallel with 3A. Do not share the engine file; write a side logger.

- Gap: the README asks for SQLite for large logs. The in-memory log already trims to a fixed cap.
- Files: `run_log.py` (new), `tests/unit/test_run_log.py` (new).
- Done when: the logger can append a metric row using the standard-library `sqlite3` and the engine is unchanged until a later package chooses to call it. The test opens a temp database and reads the row back.

**Package 3C. Sphinx.** Parallel with 3A and 3B.

- Gap: API docs are a workflow echo.
- Files: `docs/conf.py`, `docs/index.rst`, `.github/workflows/docs.yml`.
- Done when: `sphinx-build -b html docs docs/_build` is the workflow command and it imports the public modules without executing `run_simulation`.

**Package 3D. Block-retry performance.** After 1A if 1A is also editing the engine. Otherwise it can be the engine package of this phase instead of 3A, not beside 3A.

- Gap: the profile's top cost is retrying blocked tasks.
- Files: `self_replicating_factory_sim.py` only if 3A is not in progress. If 3A is in progress, fold this into 3A.
- Done when: `benchmarks/step_profile.py` shows `process_task` no longer called once per blocked module task per hour while that module stays busy, and the 500-step test still passes.

### Phase 4 — model extensions

Depends on phase 1 so new physics land on a copy that can actually run. These are independent of each other if they follow the file split below. Do not start two of them on `self_replicating_factory_sim.py` at once. The engine package is 4A. The others stay off that file and integrate in a follow-up that only 4A's owner merges.

**Package 4A. Engine extensions, one worker, after phase 3A.** 

- Gap: fault tolerance (`redundancy_factor`), network effects (a module prefers a neighbor), multi-factory is out of scope for this package.
- Files: `self_replicating_factory_sim.py`, `tests/unit/test_state_machines.py`.
- Done when: `redundancy_factor` greater than 1 keeps a failed module's type staffed by a spare if one is idle; transport distance uses a neighbor table the layout already has. A test fails a module and still completes a queued task of that type.

**Package 4B. Spatial search.** Parallel with 4A, library only.

- Gap: the floor is a static grid.
- Files: `layout_search.py` (new), `tests/unit/test_layout_search.py` (new).
- Done when: given module names and flows, the function returns positions whose total Manhattan traffic is less than or equal to the current grid on a fixed example. No engine edit.

**Package 4C. Cost model.** Parallel with 4A and 4B.

- Gap: no prices.
- Files: `economics.py` (new), `tests/unit/test_economics.py` (new).
- Done when: a pure function prices a recipe's inputs from a rate table and the test uses a table in the test file, not a live market.

**Package 4D. Spec search.** Parallel with 4A–4C.

- Gap: no spec optimizer.
- Files: `spec_search.py` (new), `tests/unit/test_spec_search.py` (new).
- Done when: the search mutates a numeric field in a spec dict, scores it with a caller-supplied function, and returns the best of a bounded number of trials. It must not launch `run_simulation` itself.

**Package 4E. Multi-factory.** After 4A, because it should reuse checkpoint and task types.

- Gap: one factory per process.
- Files: `multi_factory.py` (new), `tests/unit/test_multi_factory.py` (new).
- Done when: two `Factory` objects exchange a named shipment through an explicit transfer function. No shared global `RECIPES` mutation.

Async subsystem updates stay out of these packages until phase 2A has one runner. Adding `async` around a loop that does not wait on I/O will not speed the profile above.

## Suggested order for a group

1. Finish any review of phase 0 tests (`tests/unit/test_state_machines.py` and the adapter, registry, and dynamic-software tests).
2. Start 1A, 1B, and 1C together.
3. After 1A merges, start 2A and 2B together.
4. Start 3B, 3C, and either 3A or 3D (one engine owner).
5. Start 4B, 4C, and 4D together. Hold 4A until the engine owner from phase 3 is free. Hold 4E until 4A merges.

Each package is sized for one person. The check is a test command, not a narrative status line in another markdown file.
