#!/usr/bin/env python3
"""Read-only yard console for a factory simulation log.

This viewer does not import or change the simulation. It reads the JSON
written by Factory.generate_final_report and presents it as a text readout
or as a clickable page.

    python3 factory_console.py
    python3 factory_console.py --serve
    python3 factory_console.py --log path/to/log.json --serve
"""

from __future__ import annotations

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional


def load_log(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("simulation log must be a JSON object")
    return data


def build_readout(data: Dict[str, Any]) -> Dict[str, Any]:
    """Turn a simulation log into the fields the text and page views share."""
    status = data.get("final_status") or {}
    metrics = data.get("metrics") or {}
    tasks = data.get("completed_tasks") or []
    entries = data.get("log_entries") or []

    hours = float(status.get("time") or 0)
    modules = []
    for name, count in (status.get("modules") or {}).items():
        modules.append({"name": str(name), "ready": int(count)})
    modules.sort(key=lambda item: item["name"])

    series = []
    times = list(metrics.get("time") or [])
    battery = list(metrics.get("battery_charge") or [])
    done = list(metrics.get("tasks_completed") or [])
    blocked = list(metrics.get("blocked_tasks") or [])
    waste = list(metrics.get("waste_generated") or [])
    for index, stamp in enumerate(times):
        series.append(
            {
                "hour": float(stamp),
                "battery": _at(battery, index),
                "completed": _at(done, index),
                "blocked": _at(blocked, index),
                "waste": _at(waste, index),
            }
        )

    task_rows = []
    for task in tasks:
        if not isinstance(task, dict):
            continue
        task_rows.append(
            {
                "id": str(task.get("task_id") or ""),
                "output": str(task.get("output") or ""),
                "quantity": task.get("quantity"),
                "actual": task.get("actual_output"),
                "energy": task.get("energy_consumed"),
                "finished": task.get("completion_time"),
                "yield": task.get("quality_yield"),
            }
        )

    notes = []
    events = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        message = str(entry.get("message") or "")
        event = {
            "hour": entry.get("timestamp"),
            "level": str(entry.get("level") or "INFO"),
            "message": message,
        }
        events.append(event)
        if "blocked" in message.lower() or entry.get("level") in ("WARNING", "ERROR"):
            notes.append(event)

    return {
        "hours": hours,
        "days": hours / 24 if hours else 0,
        "completed": int(status.get("completed_tasks") or 0),
        "active": int(status.get("active_tasks") or 0),
        "blocked": int(status.get("blocked_tasks") or 0),
        "waste": status.get("waste_total"),
        "transport": int(status.get("transport_completed") or 0),
        "software": int(status.get("software_packages") or 0),
        "modules": modules,
        "series": series,
        "tasks": task_rows,
        "notes": notes[-80:],
        "events": events[-400:],
        "empty": not tasks and not series and not modules,
    }


def _at(values: List[Any], index: int) -> Optional[float]:
    if index >= len(values) or values[index] is None:
        return None
    try:
        return float(values[index])
    except (TypeError, ValueError):
        return None


def render_text(readout: Dict[str, Any]) -> str:
    """Plain readout for a terminal, using the same readout as the page."""
    if readout["empty"]:
        return (
            "No yard log is loaded.\n"
            "Run python3 self_replicating_factory_sim.py, then open factory_console.py again.\n"
            "Add --serve for the clickable page.\n"
        )

    lines = [
        f"Yard log  {readout['hours']:.1f} h   {readout['days']:.1f} d",
        (
            f"Tasks  completed {readout['completed']}   "
            f"active {readout['active']}   blocked {readout['blocked']}"
        ),
        (
            f"Waste {readout['waste']}   transport jobs {readout['transport']}   "
            f"software packages {readout['software']}"
        ),
        "",
        "Modules still ready",
    ]
    if readout["modules"]:
        for module in readout["modules"]:
            lines.append(f"  {module['name']:<16} {module['ready']}")
    else:
        lines.append("  (none recorded)")

    lines.append("")
    lines.append("Finished outputs")
    if readout["tasks"]:
        for task in readout["tasks"][-12:]:
            lines.append(
                f"  {task['finished']} h  {task['output']}  "
                f"made {task['actual']} of {task['quantity']}"
            )
    else:
        lines.append("  (none in this log)")

    if readout["notes"]:
        lines.append("")
        lines.append("Latest blocks and warnings")
        for note in readout["notes"][-8:]:
            lines.append(f"  {note['hour']} h  {note['message']}")
    lines.append("")
    return "\n".join(lines)


def render_page(readout: Dict[str, Any]) -> str:
    """Clickable control-room page. Selection is handled in the browser."""
    payload = json.dumps(readout).replace("<", "\\u003c")
    return _PAGE.replace("/*__READOUT__*/", payload)


_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Replicator</title>
<style>
  :root {
    --ink: #1c1612;
    --paper: #e6dcc8;
    --paper-2: #f4ecdc;
    --copper: #b8613a;
    --oxide: #23423d;
    --fault: #7d2e2a;
    --rule: #c9bba4;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; height: 100%; }
  body {
    background: var(--ink);
    color: var(--paper);
    font-family: "Iowan Old Style", Palatino, "Palatino Linotype", serif;
    display: grid;
    grid-template-columns: 1fr 300px;
    grid-template-rows: auto 1fr auto;
    min-height: 100%;
  }
  header {
    grid-column: 1 / -1;
    display: flex;
    justify-content: space-between;
    align-items: end;
    gap: 18px;
    padding: 18px 22px 8px;
  }
  header h1 { font-weight: 500; font-size: 28px; margin: 0; letter-spacing: -0.03em; }
  header p { margin: 4px 0 0; font-family: ui-monospace, Menlo, monospace; font-size: 13px; color: #d9cbb6; }
  .views { display: flex; gap: 8px; }
  button.view {
    border: 0;
    background: #2a241e;
    color: var(--paper);
    font: inherit;
    padding: 8px 14px;
    cursor: pointer;
  }
  button.view[aria-pressed="true"] { background: var(--copper); color: var(--ink); }
  .panel { display: none; }
  body[data-screen="floor"] .panel-floor,
  body[data-screen="yard"] .panel-yard,
  body[data-screen="modules"] .panel-modules { display: block; }
  .lead { max-width: 42rem; font-size: 18px; line-height: 1.4; }
  nav h2, aside h2, main h2 {
    font-size: 15px;
    font-weight: 500;
    margin: 0 0 8px;
  }
  button.breaker {
    display: flex;
    justify-content: space-between;
    width: 100%;
    margin: 0 0 6px;
    padding: 8px 10px;
    border: 0;
    border-left: 8px solid var(--oxide);
    background: #2a241e;
    color: var(--paper);
    font: inherit;
    text-align: left;
    cursor: pointer;
  }
  button.breaker[aria-pressed="true"] { border-left-color: var(--copper); background: #3a3128; }
  button.breaker:focus-visible, .task:focus-visible, .point:focus-visible {
    outline: 2px solid var(--copper);
    outline-offset: 2px;
  }
  main {
    grid-row: 2;
    background: var(--paper);
    color: var(--ink);
    margin: 8px;
    padding: 16px 18px 20px;
    overflow: auto;
  }
  aside { grid-row: 2; }
  .stats { display: flex; gap: 22px; font-variant-numeric: tabular-nums; margin-bottom: 12px; }
  .stats strong { display: block; font-size: 28px; font-weight: 500; }
  .stats span { font-family: ui-monospace, Menlo, monospace; font-size: 12px; }
  svg { width: 100%; height: 220px; background: var(--paper-2); display: block; }
  .point { cursor: pointer; }
  table { width: 100%; border-collapse: collapse; margin-top: 14px; }
  td, th { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--rule); font-size: 15px; }
  tr.task { cursor: pointer; }
  tr.task[aria-selected="true"] { background: #f0d3c4; }
  aside {
    grid-row: 2;
    padding: 8px 18px 24px 8px;
    overflow: auto;
  }
  aside article {
    background: #2a241e;
    padding: 12px 14px;
    min-height: 180px;
    white-space: pre-wrap;
  }
  footer {
    grid-column: 1 / -1;
    padding: 8px 22px 14px;
    font-family: ui-monospace, Menlo, monospace;
    font-size: 12px;
    color: #b7aa98;
  }
  @media (max-width: 900px) {
    body { grid-template-columns: 1fr; }
    main, aside { grid-row: auto; }
  }
  @media (prefers-reduced-motion: reduce) {
    * { scroll-behavior: auto; }
  }
</style>
</head>
<body data-screen="floor">
<header>
  <div>
    <h1>Replicator</h1>
    <p id="when"></p>
  </div>
  <div class="views" role="tablist">
    <button class="view" type="button" data-screen="floor" aria-pressed="true">Floor</button>
    <button class="view" type="button" data-screen="yard" aria-pressed="false">Yard log</button>
    <button class="view" type="button" data-screen="modules" aria-pressed="false">Modules</button>
  </div>
</header>
<main>
  <section class="panel panel-floor">
    <div class="stats" id="stats"></div>
    <p class="lead" id="floor-lead"></p>
  </section>
  <section class="panel panel-yard">
    <h2>Yard log</h2>
    <p>The record of the run: charge, finished outputs, and the lines that blocked work.</p>
    <svg id="chart" viewBox="0 0 640 220" role="img" aria-label="Battery charge and completed tasks"></svg>
    <h2>Finished outputs</h2>
    <table>
      <tbody id="tasks"></tbody>
    </table>
  </section>
  <section class="panel panel-modules">
    <h2>Modules</h2>
    <div id="breakers"></div>
  </section>
</main>
<aside>
  <h2>Selected</h2>
  <article id="detail">Choose a module, a finished output, or a point on the yard chart.</article>
  <h2>Blocks</h2>
  <div id="notes"></div>
</aside>
<footer>Floor is the run. Yard log is one section of it. Arrow keys move the module selection. <button id="reload" type="button">Reload log</button></footer>
<script>
document.getElementById("reload").addEventListener("click", () => {
  fetch("/readout").then((response) => response.json()).then((data) => {
    document.getElementById("detail").textContent = data.hours + " h, completed " + data.completed;
  });
});
</script>
<script>
const readout = /*__READOUT__*/;
document.querySelectorAll("button.view").forEach((button) => {
  button.addEventListener("click", () => {
    document.body.dataset.screen = button.dataset.screen;
    document.querySelectorAll("button.view").forEach((other) => {
      other.setAttribute("aria-pressed", other === button ? "true" : "false");
    });
  });
});
const detail = document.getElementById("detail");
const floorLead = document.getElementById("floor-lead");
floorLead.textContent = readout.empty
  ? "No log is loaded yet. Run the simulation, then reload. The yard log is the record of that run, not a separate program."
  : "This window is the factory. The floor is where the run stands. The yard log holds the chart and the finished outputs. Modules lists every circuit in the log.";
const when = document.getElementById("when");
when.textContent = readout.empty
  ? "No log loaded"
  : readout.hours.toFixed(1) + " h    " + readout.days.toFixed(1) + " d";

const stats = document.getElementById("stats");
for (const [label, value] of [
  ["Completed", readout.completed],
  ["Blocked", readout.blocked],
  ["Active", readout.active],
]) {
  const wrap = document.createElement("div");
  const strong = document.createElement("strong");
  strong.textContent = value;
  const span = document.createElement("span");
  span.textContent = label;
  wrap.append(strong, span);
  stats.append(wrap);
}

const breakers = document.getElementById("breakers");
let selectedBreaker = null;
function selectBreaker(button, module) {
  if (selectedBreaker) selectedBreaker.setAttribute("aria-pressed", "false");
  selectedBreaker = button;
  button.setAttribute("aria-pressed", "true");
  detail.textContent = module.name + "\\nready " + module.ready;
}
readout.modules.forEach((module, index) => {
  const button = document.createElement("button");
  button.className = "breaker";
  button.type = "button";
  button.setAttribute("aria-pressed", "false");
  button.dataset.breaker = module.name;
  button.textContent = module.name + "  " + module.ready;
  button.addEventListener("click", () => selectBreaker(button, module));
  breakers.append(button);
  if (index === 0) selectBreaker(button, module);
});
if (!readout.modules.length) {
  detail.textContent = readout.empty
    ? "Run the simulation first. The console reads factory_simulation_log.json and does not start a run by itself."
    : "The log did not record module counts.";
}

const svg = document.getElementById("chart");
const series = readout.series;
function drawChart() {
  svg.replaceChildren();
  if (series.length < 2) {
    const text = document.createElementNS("http://www.w3.org/2000/svg", "text");
    text.setAttribute("x", "20");
    text.setAttribute("y", "40");
    text.textContent = "Not enough hourly samples to draw.";
    svg.append(text);
    return;
  }
  const batteries = series.map((row) => row.battery).filter((v) => v !== null);
  const hi = Math.max(...batteries, 1);
  const lo = Math.min(...batteries, 0);
  const span = hi - lo || 1;
  const pts = series.map((row, i) => {
    const x = 20 + (i / (series.length - 1)) * 600;
    const y = row.battery === null ? 110 : 200 - ((row.battery - lo) / span) * 170;
    return { x, y, row };
  });
  const poly = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
  poly.setAttribute("fill", "none");
  poly.setAttribute("stroke", "#b8613a");
  poly.setAttribute("stroke-width", "2");
  poly.setAttribute("points", pts.map((p) => p.x + "," + p.y).join(" "));
  svg.append(poly);
  pts.forEach((p) => {
    const dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    dot.setAttribute("cx", p.x);
    dot.setAttribute("cy", p.y);
    dot.setAttribute("r", "5");
    dot.setAttribute("fill", "#23423d");
    dot.setAttribute("class", "point");
    dot.setAttribute("tabindex", "0");
    dot.addEventListener("click", () => {
      detail.textContent = [
        p.row.hour + " h",
        "battery " + p.row.battery,
        "completed " + p.row.completed,
        "blocked " + p.row.blocked,
        "waste " + p.row.waste,
      ].join("\\n");
    });
    svg.append(dot);
  });
}
drawChart();

const tbody = document.getElementById("tasks");
readout.tasks.forEach((task) => {
  const row = document.createElement("tr");
  row.className = "task";
  row.tabIndex = 0;
  row.dataset.output = task.output;
  for (const value of [task.finished, task.output, task.actual]) {
    const cell = document.createElement("td");
    cell.textContent = value;
    row.append(cell);
  }
  row.addEventListener("click", () => {
    document.querySelectorAll(".task").forEach((el) => el.removeAttribute("aria-selected"));
    row.setAttribute("aria-selected", "true");
    detail.textContent = [
      task.output,
      "id " + task.id,
      "made " + task.actual + " of " + task.quantity,
      "energy " + task.energy,
      "yield " + task.yield,
      "finished " + task.finished + " h",
    ].join("\\n");
  });
  tbody.append(row);
});

const notes = document.getElementById("notes");
readout.notes.slice(-6).forEach((note) => {
  const button = document.createElement("button");
  button.className = "breaker";
  button.type = "button";
  button.textContent = note.hour + " h  " + note.message;
  button.addEventListener("click", () => { detail.textContent = note.level + "\\n" + note.message; });
  notes.append(button);
});

document.addEventListener("keydown", (event) => {
  const buttons = [...document.querySelectorAll("button.breaker")];
  const current = buttons.findIndex((button) => button.getAttribute("aria-pressed") === "true");
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault();
    const next = event.key === "ArrowDown" ? current + 1 : current - 1;
    const button = buttons[(next + buttons.length) % buttons.length];
    if (button) button.click();
  }
});
</script>
</body>
</html>
"""


def make_server(readout: Dict[str, Any], host: str, port: int, log_path: Optional[str] = None) -> ThreadingHTTPServer:
    page = render_page(readout).encode("utf-8")

    def readout_bytes() -> bytes:
        data = readout
        if log_path:
            try:
                data = build_readout(load_log(log_path))
            except (OSError, ValueError, json.JSONDecodeError):
                data = readout
        return json.dumps(data).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 - stdlib handler name
            if self.path.startswith("/readout"):
                payload, kind = readout_bytes(), "application/json"
            else:
                payload, kind = page, "text/html; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, fmt: str, *args: Any) -> None:
            return

    return ThreadingHTTPServer((host, port), Handler)


def serve(readout: Dict[str, Any], host: str, port: int, log_path: Optional[str] = None) -> None:
    server = make_server(readout, host, port, log_path)
    bound_host, bound_port = server.server_address[:2]
    print(f"Yard log at http://{bound_host}:{bound_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Read a factory simulation log")
    parser.add_argument("--log", default="factory_simulation_log.json")
    parser.add_argument("--serve", action="store_true", help="Open the clickable page")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)

    try:
        data = load_log(args.log)
    except FileNotFoundError:
        data = {}
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Could not read {args.log}: {exc}", file=sys.stderr)
        return 1

    readout = build_readout(data)
    if args.serve:
        serve(readout, args.host, args.port, args.log)
        return 0
    sys.stdout.write(render_text(readout))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
