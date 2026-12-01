"""The factory shell turns a log into a process with states."""

import asyncio

from factory_console import build_readout
from factory_shell import (
    chain_view,
    closure_sentence,
    chains_from_recipes,
    chapters,
    dependency_chart,
    explain,
    finish_spark,
    flowchart,
    frame_hours,
    playhead,
    process_map,
    readout_at,
    stage_board,
    stock_chart,
    storyboard,
)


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
    hours = frame_hours(build_readout(_log()))
    assert 1.0 in hours and 2.5 in hours
    early = stage_board(readout_at(build_readout(_log()), 1.0, final=False))
    early_board = {stage["id"]: stage for stage in early}
    assert early_board["dig"]["state"] != "done"
    assert "you are here" in process_map(board.values() if False else list(board.values()), "make")
    assert "silicon ore" in stock_chart(build_readout(_log()))
    assert "Make parts" in dependency_chart(list(board.values()))
    chains = chain_view(build_readout(_log()))
    assert "[silicon ore]" in chains
    assert "pure silicon" in chains
    assert "[pure silicon]" not in chains
    assert "same time" in chains or "at the same time" in chains or "while the others" in chains
    beats = storyboard(build_readout(_log()))
    early = beats[0]["readout"]
    final = beats[-1]["readout"]
    ghosted = chain_view(early, final)
    assert "<silicon ore>" in ghosted
    assert "[silicon ore]" not in ghosted
    assert "●" in playhead(0, len(beats))
    assert len(finish_spark(beats)) == len(beats)
    assert chapters(beats)[0][0] == "Power"
    last = beats[-1]["readout"]
    assert last["series"]
    assert stage_board(last)[0]["state"] == "charged"
    names = [name for name, _steps in chains_from_recipes()]
    assert "Silicon" in names and "Carbon" in names
    assert len(names) >= 8
    beats = storyboard(build_readout(_log()))
    assert len(beats) >= 3
    assert beats[0]["readout"]["tasks"] == []
    assert any(task.get("output") == "silicon_ore" for task in beats[-1]["readout"]["tasks"])
    drawn = flowchart(list(board.values()), "dig")
    assert "──▶" in drawn
    assert "Dig" in drawn
    assert "did not close" in closure_sentence(build_readout(_log()))
    assert "chain" in closure_sentence(build_readout(_log()))
    assert "you are here" in chain_view(build_readout(_log()), active="Silicon")


def test_shell_shows_the_flow(tmp_path):
    from factory_shell import ReplicatorShell

    path = tmp_path / "log.json"
    path.write_text(__import__("json").dumps(_log()), encoding="utf-8")

    async def launch():
        app = ReplicatorShell(path)
        async with app.run_test() as pilot:
            await pilot.pause()
            from factory_shell import ChainLine
            lanes = " ".join(str(line.render()) for line in app.query(ChainLine))
            assert "you are here" in lanes
            detail = str(app.query_one("#detail").render())
            assert "Make parts" in detail or "copy did not close" in str(app.query_one("#chart").render()).lower() or "did not close" in str(app.query_one("#chart").render())

    asyncio.run(launch())
