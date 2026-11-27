"""The factory shell turns a log into a process with states."""

import asyncio

from factory_console import build_readout
from factory_shell import explain, stage_board


def _log():
    return {
        "final_status": {
            "time": 12,
            "completed_tasks": 1,
            "active_tasks": 0,
            "blocked_tasks": 2,
            "modules": {"mining": 1, "assembly": 1},
            "waste_total": 0.5,
        },
        "metrics": {
            "time": [0, 1, 2],
            "battery_charge": [500, 490, 470],
            "tasks_completed": [0, 0, 1],
            "blocked_tasks": [0, 1, 2],
            "waste_generated": [0, 0.2, 0.5],
        },
        "completed_tasks": [
            {
                "task_id": "task_00001_silicon_ore",
                "output": "silicon_ore",
                "quantity": 10,
                "actual_output": 9.2,
                "completion_time": 2.5,
            }
        ],
        "log_entries": [
            {"timestamp": 1.0, "level": "INFO", "message": "Task t blocked - no cnc available"}
        ],
    }


def test_stages_follow_the_process():
    board = {stage["id"]: stage for stage in stage_board(build_readout(_log()))}
    assert [stage["id"] for stage in stage_board(build_readout(_log()))] == [
        "power",
        "dig",
        "refine",
        "make",
        "copy",
    ]
    assert board["power"]["state"] == "charged"
    assert board["dig"]["state"] == "done"
    assert board["make"]["state"] == "blocked"
    assert board["refine"]["state"] == "waiting"
    assert board["copy"]["state"] == "ready"
    text = explain(board["make"])
    assert "blocked" in text
    assert "cnc" in text


def test_shell_shows_the_flow(tmp_path):
    from factory_shell import ReplicatorShell

    path = tmp_path / "log.json"
    path.write_text(__import__("json").dumps(_log()), encoding="utf-8")

    async def launch():
        app = ReplicatorShell(path)
        async with app.run_test() as pilot:
            await pilot.pause()
            detail = app.query_one("#detail")
            rendered = str(detail.render())
            assert "Power" in rendered
            await pilot.press("right")
            rendered = str(app.query_one("#detail").render())
            assert "Dig" in rendered

    asyncio.run(launch())
