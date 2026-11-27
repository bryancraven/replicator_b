#!/usr/bin/env python3
"""Bounded CPython profile of the built-in factory step loop.

Portable: standard-library profiler only. Prints function shares, not a
hardware identity. A full replication to the time limit is intentionally
not what this script runs.

    python3 benchmarks/step_profile.py
"""

import cProfile
import io
import pstats
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from self_replicating_factory_sim import CONFIG, Factory, ResourceType


def main():
    config = dict(CONFIG)
    config["enable_weather"] = False
    config["enable_degradation"] = False
    factory = Factory(config)
    factory.create_production_task(ResourceType.MINING_MODULE, 1)

    profiler = cProfile.Profile()
    profiler.enable()
    started = time.perf_counter()
    steps = 2000
    for _ in range(steps):
        factory.simulate_step(0.1)
    elapsed = time.perf_counter() - started
    profiler.disable()

    print(
        f"steps={steps} elapsed_s={elapsed:.3f} "
        f"completed={len(factory.completed_tasks)} "
        f"blocked={len(factory.blocked_tasks)} "
        f"active={len(factory.active_tasks)} "
        f"queued={len(factory.task_queue)}"
    )
    stream = io.StringIO()
    stats = pstats.Stats(profiler, stream=stream).sort_stats("tottime")
    stats.print_stats(15)
    print(stream.getvalue())


if __name__ == "__main__":
    main()
