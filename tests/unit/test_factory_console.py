"""The yard console reads a simulation log and does not run the factory."""

import json
from http.client import HTTPConnection
from threading import Thread

from factory_console import build_readout, main, make_server, render_page, render_text


def _log():
    return {
        "final_status": {
            "time": 12,
            "completed_tasks": 1,
            "active_tasks": 0,
            "blocked_tasks": 2,
            "modules": {"mining": 1, "assembly": 1},
            "waste_total": 0.5,
            "transport_completed": 3,
            "software_packages": 0,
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
                "energy_consumed": 4,
                "completion_time": 2.5,
                "quality_yield": 0.92,
                "waste_generated": {},
            }
        ],
        "log_entries": [
            {"timestamp": 1.0, "level": "INFO", "message": "Task t blocked - no cnc available"}
        ],
    }


def test_readout_and_text_use_the_log():
    readout = build_readout(_log())
    assert readout["tasks"][0]["output"] == "silicon_ore"
    assert readout["modules"][0]["name"] == "assembly"
    assert any("cnc" in note["message"] for note in readout["notes"])
    text = render_text(readout)
    assert "silicon_ore" in text
    assert "blocked 2" in text


def test_page_embeds_the_same_readout_for_clicks():
    readout = build_readout(_log())
    page = render_page(readout)
    assert "data-breaker" in page or "dataset.breaker" in page
    assert "silicon_ore" in page
    assert "button.breaker" in page
    assert readout["tasks"][0]["id"] in page


def test_text_command_prints_the_log(tmp_path, capsys):
    path = tmp_path / "log.json"
    path.write_text(json.dumps(_log()), encoding="utf-8")
    assert main(["--log", str(path)]) == 0
    captured = capsys.readouterr()
    assert "silicon_ore" in captured.out


def test_readout_reloads_when_the_log_file_changes(tmp_path):
    path = tmp_path / "log.json"
    path.write_text(json.dumps(_log()), encoding="utf-8")
    readout = build_readout(json.loads(path.read_text(encoding="utf-8")))
    server = make_server(readout, "127.0.0.1", 0, str(path))
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        connection = HTTPConnection("127.0.0.1", server.server_address[1], timeout=2)
        connection.request("GET", "/")
        assert connection.getresponse().status == 200
        connection.request("GET", "/readout")
        first = json.loads(connection.getresponse().read().decode("utf-8"))
        assert first["completed"] == 1
        updated = _log()
        updated["final_status"]["completed_tasks"] = 4
        path.write_text(json.dumps(updated), encoding="utf-8")
        connection.request("GET", "/readout")
        second = json.loads(connection.getresponse().read().decode("utf-8"))
        assert second["completed"] == 4
    finally:
        server.shutdown()
        server.server_close()


def test_serve_returns_the_page_and_json():
    readout = build_readout(_log())
    server = make_server(readout, "127.0.0.1", 0)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        connection = HTTPConnection("127.0.0.1", server.server_address[1], timeout=2)
        connection.request("GET", "/")
        page = connection.getresponse()
        page_body = page.read().decode("utf-8")
        assert page.status == 200
        assert "silicon_ore" in page_body
        connection.request("GET", "/readout")
        payload = connection.getresponse()
        data = json.loads(payload.read().decode("utf-8"))
        assert data["tasks"][0]["output"] == "silicon_ore"
        assert data["completed"] == 1
    finally:
        server.shutdown()
        server.server_close()
