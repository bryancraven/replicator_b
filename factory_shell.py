#!/usr/bin/env python3
"""Local full-screen shell for a factory log.

The window is the process, not a browser page. Power, dig, refine, parts,
and the copy are stages. Each stage shows its state. Arrow keys and clicks
open the one you want. r reloads the log. q quits.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from factory_console import build_readout, load_log

REFINED = {
    "steel",
    "plastic",
    "glass",
    "copper_wire",
    "aluminum_sheet",
    "pure_silicon",
    "polymer_resin",
    "lubricant",
    "coolant",
    "ceramic",
    "silicone",
    "hydrochloric_acid",
    "sodium_hydroxide",
}

MODULE_STAGE = {
    "mining": "dig",
    "refining": "refine",
    "chemical": "refine",
    "thermal": "refine",
    "recycling": "refine",
    "electronics": "make",
    "mechanical": "make",
    "cnc": "make",
    "laser": "make",
    "software": "make",
    "cleanroom": "make",
    "assembly": "copy",
    "transport": "copy",
    "power": "power",
    "control": "copy",
    "testing": "copy",
}

NOTE_KEYS = {
    "power": ("battery", "energy", "solar", "power"),
    "dig": ("mining", " ore", "ore "),
    "refine": ("refin", "chemical", "steel", "furnace", "plastic"),
    "make": ("cnc", "electronic", "mechanical", "laser"),
    "copy": ("_module", "replicat"),
}

STAGE_ORDER = ("power", "dig", "refine", "make", "copy")
STAGE_TITLE = {
    "power": "Power",
    "dig": "Dig",
    "refine": "Refine",
    "make": "Make parts",
    "copy": "Build copy",
}


def output_stage(name: str) -> str:
    lowered = name.lower()
    if lowered.endswith("_module"):
        return "copy"
    if lowered.endswith("_ore"):
        return "dig"
    if lowered in REFINED:
        return "refine"
    return "make"


def stage_board(readout: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Five stages, in process order, each with a plain state."""
    finished: Dict[str, List[Dict[str, Any]]] = {key: [] for key in STAGE_ORDER}
    for task in readout.get("tasks") or []:
        finished[output_stage(str(task.get("output") or ""))].append(task)

    machines: Dict[str, List[Dict[str, Any]]] = {key: [] for key in STAGE_ORDER}
    for module in readout.get("modules") or []:
        stage = MODULE_STAGE.get(str(module.get("name") or ""), "copy")
        machines[stage].append(module)

    notes: Dict[str, List[Dict[str, Any]]] = {key: [] for key in STAGE_ORDER}
    for note in readout.get("notes") or []:
        message = str(note.get("message") or "").lower()
        for stage, keys in NOTE_KEYS.items():
            if any(key in message for key in keys):
                notes[stage].append(note)

    series = readout.get("series") or []
    battery = series[-1].get("battery") if series else None
    active = int(readout.get("active") or 0)

    board = []
    work_started = False
    for key in STAGE_ORDER:
        if key == "power":
            if battery is None:
                state, summary = "unknown", "No charge recorded"
            elif battery <= 0:
                state, summary = "empty", "Battery is empty"
            elif battery < 100:
                state, summary = "low", f"Battery {battery:g} kWh"
            else:
                state, summary = "charged", f"Battery {battery:g} kWh"
        else:
            done = bool(finished[key])
            blocked = bool(notes[key]) and not done
            standing = any(int(item.get("ready") or 0) > 0 for item in machines[key])
            if blocked:
                state, summary = "blocked", "Blocked"
            elif done:
                state, summary = "done", f"{len(finished[key])} finished"
            elif not work_started and active:
                state, summary = "working", "In progress"
                work_started = True
            elif standing:
                state, summary = "ready", "Station is up"
            else:
                state, summary = "waiting", "Not yet"
                if not work_started:
                    work_started = True
        board.append(
            {
                "id": key,
                "title": STAGE_TITLE[key],
                "state": state,
                "summary": summary,
                "finished": finished[key],
                "machines": machines[key],
                "notes": notes[key],
            }
        )
    return board


def explain(stage: Dict[str, Any]) -> str:
    """Sentences for the selected stage."""
    lines = [f"{stage['title']} is {stage['state']}.", stage["summary"], ""]
    if stage["machines"]:
        lines.append("Machines")
        for machine in stage["machines"]:
            lines.append(f"  {machine['name']}  {machine['ready']} ready")
        lines.append("")
    if stage["finished"]:
        lines.append("Finished here")
        for task in stage["finished"][-8:]:
            lines.append(
                f"  {task.get('finished')} h  {task.get('output')}  "
                f"made {task.get('actual')} of {task.get('quantity')}"
            )
        lines.append("")
    if stage["notes"]:
        lines.append("Why it stopped")
        for note in stage["notes"][-6:]:
            lines.append(f"  {note.get('hour')} h  {note.get('message')}")
    elif stage["state"] == "waiting":
        lines.append("Nothing in the log has reached this stage.")
    elif stage["state"] == "done":
        lines.append("This stage has produced something.")
    return "\n".join(lines).rstrip() + "\n"


def load_board(path: Path) -> tuple[Dict[str, Any], List[Dict[str, Any]]]:
    try:
        data = load_log(str(path))
    except FileNotFoundError:
        data = {}
    readout = build_readout(data)
    return readout, stage_board(readout)


from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.widgets import Footer, Header, Static


class StageCard(Static):
    def __init__(self, stage: Dict[str, Any]) -> None:
        super().__init__(id=f"stage-{stage['id']}")
        self.stage = stage
        self.add_class(stage["state"])

    def on_mount(self) -> None:
        self.border_title = self.stage["title"]
        self.update(f"{self.stage['state']}\n{self.stage['summary']}")

    def on_click(self) -> None:
        self.app.select_stage(self.stage["id"])  # type: ignore[attr-defined]

class ReplicatorShell(App[None]):
    CSS = """
    Screen { background: #1c1612; color: #e6dcc8; }
    #flow { height: 9; padding: 1 1 0 1; }
    StageCard {
        width: 1fr;
        height: 7;
        margin: 0 1;
        padding: 1 1;
        background: #2a241e;
        border: solid #c9bba4;
        content-align: center middle;
    }
    StageCard.charged, StageCard.done { background: #23423d; }
    StageCard.working { background: #b8613a; color: #1c1612; }
    StageCard.blocked, StageCard.empty { background: #7d2e2a; }
    StageCard.low { background: #8a5a32; }
    StageCard.selected { border: solid #e6dcc8; }
    #detail {
        height: 1fr;
        margin: 1 2;
        padding: 1 2;
        background: #2a241e;
    }
    """
    BINDINGS = [
        Binding("left", "move(-1)", "Previous"),
        Binding("right", "move(1)", "Next"),
        Binding("r", "reload", "Reload"),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self, log_path: Path) -> None:
        super().__init__()
        self.log_path = log_path
        self.readout: Dict[str, Any] = {}
        self.board: List[Dict[str, Any]] = []
        self.selected = 0

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        yield Horizontal(id="flow")
        yield Static(id="detail")
        yield Footer()

    def on_mount(self) -> None:
        self.title = "Replicator"
        self.sub_title = "factory shell"
        self._load()

    def _load(self) -> None:
        self.readout, self.board = load_board(self.log_path)
        flow = self.query_one("#flow", Horizontal)
        flow.remove_children()
        for stage in self.board:
            flow.mount(StageCard(stage))
        hours = self.readout.get("hours") or 0
        self.sub_title = "no log yet" if self.readout.get("empty") else f"{hours:.1f} h"
        self._show()

    def select_stage(self, stage_id: str) -> None:
        for index, stage in enumerate(self.board):
            if stage["id"] == stage_id:
                self.selected = index
                break
        self._show()

    def _show(self) -> None:
        if not self.board:
            return
        stage = self.board[self.selected]
        for card in self.query(StageCard):
            card.set_class(card.stage["id"] == stage["id"], "selected")
        intro = ""
        if self.readout.get("empty"):
            intro = (
                "No log is loaded. Run the simulation, then press r.\n"
                "The shell reads the log. It does not start a run.\n\n"
            )
        self.query_one("#detail", Static).update(intro + explain(stage))

    def action_move(self, step: int) -> None:
        if not self.board:
            return
        self.selected = (self.selected + step) % len(self.board)
        self._show()

    def action_reload(self) -> None:
        self._load()


def run_shell(path: Path) -> None:
    ReplicatorShell(path).run()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Open the factory as a local shell")
    parser.add_argument("--log", default="factory_simulation_log.json")
    args = parser.parse_args(argv)
    try:
        run_shell(Path(args.log))
    except ModuleNotFoundError:
        print("Install textual to use the shell: python3 -m pip install textual")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
