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
                f"  {task.get('finished')} h  {plain(task.get('output'))}  "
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


def frame_hours(readout: Dict[str, Any]) -> List[float]:
    """Hours you can step to: samples, finished work, and blocks."""
    hours = [float(row["hour"]) for row in readout.get("series") or []]
    for task in readout.get("tasks") or []:
        if task.get("finished") is not None:
            hours.append(float(task["finished"]))
    for note in readout.get("notes") or []:
        if note.get("hour") is not None:
            hours.append(float(note["hour"]))
    if not hours:
        return [0.0]
    return sorted(set(hours))


def readout_at(readout: Dict[str, Any], hour: float, *, final: bool = False) -> Dict[str, Any]:
    """The log as it stood at one hour. Machine counts appear on the last frame."""
    sliced = dict(readout)
    sliced["tasks"] = [
        task for task in readout.get("tasks") or []
        if task.get("finished") is not None and float(task["finished"]) <= hour + 1e-9
    ]
    sliced["notes"] = [
        note for note in readout.get("notes") or []
        if note.get("hour") is not None and float(note["hour"]) <= hour + 1e-9
    ]
    sliced["series"] = [
        row for row in readout.get("series") or []
        if float(row["hour"]) <= hour + 1e-9
    ]
    sliced["completed"] = len(sliced["tasks"])
    if sliced["series"]:
        last = sliced["series"][-1]
        if last.get("blocked") is not None:
            sliced["blocked"] = int(last["blocked"])
    if not final:
        sliced["modules"] = []
    sliced["empty"] = False
    return sliced


def _blank_readout(readout: Dict[str, Any]) -> Dict[str, Any]:
    blank = dict(readout)
    blank["tasks"] = []
    blank["notes"] = []
    blank["modules"] = []
    blank["series"] = []
    blank["completed"] = 0
    blank["active"] = 0
    blank["blocked"] = 0
    blank["empty"] = False
    return blank


def plain(name: str) -> str:
    """carbon_ore becomes carbon ore."""
    return str(name).replace("_", " ")


def _with_progress(
    readout: Dict[str, Any],
    tasks: List[Dict[str, Any]],
    notes: List[Dict[str, Any]],
    modules: Dict[str, int],
    hour: float,
) -> Dict[str, Any]:
    view = dict(readout)
    view["tasks"] = list(tasks)
    view["notes"] = list(notes)
    view["modules"] = [{"name": name, "ready": count} for name, count in sorted(modules.items())]
    view["completed"] = len(tasks)
    view["series"] = [
        row for row in readout.get("series") or []
        if float(row.get("hour") or 0) <= hour + 1e-9
    ]
    view["empty"] = False
    return view


def moving_stage(board: List[Dict[str, Any]]) -> Optional[str]:
    """The stage that is working, otherwise the one that is blocked."""
    for state in ("working", "blocked"):
        for stage in board:
            if stage["state"] == state:
                return stage["id"]
    return None


def _focus_for_message(message: str) -> str:
    lowered = message.lower()
    if "initialized module" in lowered:
        kind = lowered.split()[-1].rsplit("_", 1)[0]
        return MODULE_STAGE.get(kind, "copy")
    for stage, keys in NOTE_KEYS.items():
        if any(key in lowered for key in keys):
            return stage
    return "power"


def storyboard(readout: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Play order: the start, then blocks and finished outputs by time."""
    modules = {
        str(item.get("name")): int(item.get("ready") or 0)
        for item in readout.get("modules") or []
    }
    beats = [
        {
            "caption": "Run starts. Nothing has moved yet.",
            "readout": _blank_readout(readout),
            "focus": "power",
        }
    ]
    moments = []
    for note in readout.get("notes") or []:
        moments.append((float(note.get("hour") or 0), 0, "note", note))
    for task in readout.get("tasks") or []:
        moments.append((float(task.get("finished") or 0), 1, "task", task))
    moments.sort(key=lambda item: (item[0], item[1]))
    notes: List[Dict[str, Any]] = []
    tasks: List[Dict[str, Any]] = []
    for _hour, _order, kind, item in moments:
        if kind == "note":
            notes = notes + [item]
            caption = plain(str(item.get("message") or "Blocked"))
            focus = _focus_for_message(caption)
        else:
            tasks = tasks + [item]
            caption = f"Finished {plain(item.get('output'))}"
            focus = output_stage(str(item.get("output") or ""))
        hour = float(item.get("hour") or item.get("finished") or 0)
        beats.append(
            {
                "caption": caption,
                "readout": _with_progress(readout, tasks, notes, modules, hour),
                "focus": focus,
            }
        )
    return beats


def flowchart(board: List[Dict[str, Any]], selected: str) -> str:
    """One horizontal flowchart. The open box is where you are."""
    tops, titles, states, bottoms, marks = [], [], [], [], []
    for stage in board:
        inner = 12
        here = stage["id"] == selected
        edge = "═" if here else "─"
        side = "║" if here else "│"
        tops.append(("╔" if here else "┌") + edge * (inner + 2) + ("╗" if here else "┐"))
        titles.append(f"{side} {stage['title'][:inner].ljust(inner)} {side}")
        states.append(f"{side} {stage['state'][:inner].ljust(inner)} {side}")
        bottoms.append(("╚" if here else "└") + edge * (inner + 2) + ("╝" if here else "┘"))
        marks.append(" " * (inner + 4))
    link_top = "   "
    link_mid = "──▶"
    rows = [
        link_top.join(tops),
        link_mid.join(titles),
        link_top.join(states),
        link_top.join(bottoms),
        "   ".join(marks),
    ]
    return "\n".join(rows)


def _tank(amount: float, peak: float) -> str:
    cells = 10
    filled = 0 if peak <= 0 else int(round(cells * min(1.0, amount / peak)))
    return "█" * filled + "░" * (cells - filled)


def process_map(board: List[Dict[str, Any]], selected: str) -> str:
    """A one-screen map of the process and where you are standing."""
    titles = []
    tanks = []
    states = []
    marks = []
    stocks = []
    for stage in board:
        total = 0.0
        for task in stage.get("finished") or []:
            try:
                total += float(task.get("actual") or 0)
            except (TypeError, ValueError):
                pass
        stocks.append(total)
        title = stage["title"]
        state = stage["state"]
        width = max(len(title), len(state), 10)
        titles.append(title.center(width))
        states.append(state.center(width))
        tanks.append("HELD")  # replaced below once peak is known
        marks.append(("▲ you" if stage["id"] == selected else "").center(width))
    peak = max(stocks) if any(stocks) else 1.0
    tanks = []
    for stage, stock in zip(board, stocks):
        width = max(len(stage["title"]), len(stage["state"]), 10)
        tanks.append(_tank(stock, peak).ljust(width)[:width].center(width))
    gap = " → "
    return (
        "PLANT\n"
        + gap.join(titles)
        + "\n"
        + gap.join(tanks)
        + "\n"
        + gap.join(states)
        + "\n"
        + gap.join(marks)
        + "\nyou are here. buffer level shows how much that stage has finished, scaled to the fullest stage"
    )


def _bars(pairs: List[tuple], width: int = 24) -> str:
    if not pairs:
        return "  nothing recorded yet\n"
    peak = max(value for _label, value in pairs) or 1
    lines = []
    for label, value in pairs:
        filled = int(round(width * value / peak))
        shown = f"{value:.0f}" if value >= 10 else f"{value:.1f}"
        lines.append(f"  {label:<22} {'█' * max(filled, 1 if value else 0)} {shown}")
    return "\n".join(lines) + "\n"


def chains_from_recipes() -> tuple:
    """One lane per raw material, each a short path through the real recipes."""
    from collections import defaultdict
    from self_replicating_factory_sim import RECIPES

    consumers = defaultdict(list)
    roots = []
    for recipe in RECIPES:
        name = recipe.output.value
        if not recipe.inputs and not name.endswith(("_program", "_firmware", "_model", "_system")):
            roots.append(name)
        for item in recipe.inputs:
            consumers[item.value].append(name)
    lanes = []
    for ore in roots:
        path = [ore]
        seen = {ore}
        node = ore
        for _step in range(3):
            nxt = [item for item in consumers[node] if item not in seen and not item.endswith("_module")]
            if not nxt:
                break
            stem = ore.replace("_ore", "")
            preferred = [item for item in nxt if stem and stem in item]
            pool = preferred or nxt
            pool.sort(key=lambda item: (0 if item.startswith("pure_") else 1, len(item), item))
            node = pool[0]
            seen.add(node)
            path.append(node)
        title = ore.replace("_ore", "").replace("_", " ").title()
        lanes.append((title, tuple(path)))
    lanes.append(("Software", ("plc_program", "control_board")))
    return tuple(lanes)


def current_chains() -> tuple:
    try:
        return chains_from_recipes()
    except Exception:
        return (
            ("Silicon", ("silicon_ore", "pure_silicon", "silicon_wafer")),
            ("Iron", ("iron_ore", "steel")),
            ("Software", ("plc_program", "control_board")),
        )


def _done_names(readout: Dict[str, Any]) -> set:
    return {str(task.get("output") or "") for task in readout.get("tasks") or []}


def frontier_chain(readout: Dict[str, Any], stage_id: Optional[str] = None) -> Optional[str]:
    """The chain whose next unfinished step is the one in front of you."""
    done = _done_names(readout)
    fallback = None
    for name, steps in current_chains():
        for index, step in enumerate(steps):
            if step in done:
                continue
            if index > 0 and steps[index - 1] not in done:
                break
            if stage_id is None or output_stage(step) == stage_id:
                return name
            fallback = fallback or name
            break
    return fallback


def chain_name_for(output: str) -> Optional[str]:
    for name, steps in current_chains():
        if output in steps:
            return name
    return None


def chain_view(
    readout: Dict[str, Any],
    final: Optional[Dict[str, Any]] = None,
    active: Optional[str] = None,
) -> str:
    """Parallel chains. Brackets are done now. Angle brackets are still ahead."""
    done = _done_names(readout)
    later = _done_names(final) - done if final else set()
    lines = [
        "Parallel chains. A row can run while the others run.",
        "In a row, each step waits on the step to its left.",
        "[done]   <ahead>   plain = never in this run",
        "",
    ]
    for name, steps in current_chains():
        parts = []
        for step in steps:
            label = plain(step)
            if step in done:
                parts.append(f"[{label}]")
            elif step in later:
                parts.append(f"<{label}>")
            else:
                parts.append(label)
        marker = "  ◀ you are here" if name == active else ""
        lines.append(f"{name:<10} " + " → ".join(parts) + marker)
    lines.append("")
    lines.append("The rows meet when a module for the copy is built.")
    return "\n".join(lines)


def _chain_rows(readout: Dict[str, Any], final: Optional[Dict[str, Any]], active: Optional[str]):
    """Text and stage id for each clickable chain."""
    done = _done_names(readout)
    later = _done_names(final) - done if final else set()
    rows = []
    for name, steps in current_chains():
        parts = []
        for step in steps:
            label = plain(step)
            if step in done:
                parts.append(f"[{label}]")
            elif step in later:
                parts.append(f"<{label}>")
            else:
                parts.append(label)
        marker = "◀ you are here  " if name == active else " " * 16
        text = f"{name:<12} " + " → ".join(parts) + "  " + marker.rstrip()
        rows.append((text, output_stage(steps[0])))
    return rows


def closure_sentence(readout: Dict[str, Any]) -> str:
    """One line: the copy closed, or the first unfinished step and its chain."""
    done = _done_names(readout)
    built = [name for name in done if name.endswith("_module")]
    if built:
        return f"The copy closed. {plain(built[0])} is built."
    for name, steps in current_chains():
        for index, step in enumerate(steps):
            if step in done:
                continue
            if index > 0 and steps[index - 1] not in done:
                break
            reason = ""
            for note in reversed(readout.get("notes") or []):
                message = str(note.get("message") or "")
                if step in message.replace(" ", "_") or plain(step) in message:
                    if " blocked - " in message:
                        reason = " It is blocked: " + message.split(" blocked - ", 1)[1].rstrip(".") + "."
                    break
            return (
                f"The copy did not close. {plain(step)} has not been finished, "
                f"on the {name} chain.{reason}"
            )
    return "The copy did not close. No module has been built."


def playhead(index: int, total: int, width: int = 42) -> str:
    """Loom-style scrub bar. The dot is the moment you are watching."""
    if total <= 1:
        return "●  1/1"
    pos = int(round(index / (total - 1) * (width - 1)))
    bar = ["─"] * width
    bar[max(0, min(width - 1, pos))] = "●"
    return "".join(bar) + f"  {index + 1}/{total}"


def finish_spark(beats: List[Dict[str, Any]]) -> str:
    """How finished work accumulates. The shape is the whole run."""
    counts = [len(beat["readout"].get("tasks") or []) for beat in beats]
    if not counts:
        return ""
    glyphs = "▁▂▃▄▅▆▇█"
    peak = max(counts) or 1
    return "".join(glyphs[min(7, int(value / peak * 7))] for value in counts)


def chapters(beats: List[Dict[str, Any]]) -> List[tuple]:
    """First beat where each stage becomes the thing that just happened."""
    found = []
    seen = set()
    for index, beat in enumerate(beats):
        focus = beat.get("focus") or "power"
        if focus in seen:
            continue
        seen.add(focus)
        found.append((STAGE_TITLE.get(focus, focus), index))
    return found


def stock_chart(readout: Dict[str, Any]) -> str:
    """Relative amounts of what has been finished."""
    totals: Dict[str, float] = {}
    for task in readout.get("tasks") or []:
        name = str(task.get("output") or "")
        try:
            amount = float(task.get("actual") or 0)
        except (TypeError, ValueError):
            amount = 0
        totals[plain(name)] = totals.get(plain(name), 0) + amount
    ranked = sorted(totals.items(), key=lambda item: item[1], reverse=True)[:6]
    return "Finished stock\n" + _bars(ranked)


def wait_chart(readout: Dict[str, Any]) -> str:
    """How often each stage shows up in a block, and the blocked-task trace."""
    counts = {key: 0 for key in STAGE_ORDER if key != "power"}
    for note in readout.get("notes") or []:
        message = str(note.get("message") or "").lower()
        for stage, keys in NOTE_KEYS.items():
            if stage == "power":
                continue
            if any(key in message for key in keys):
                counts[stage] += 1
    lines = ["Waits\n" + _bars([(STAGE_TITLE[key], count) for key, count in counts.items()])]
    blocked = [
        float(row["blocked"])
        for row in readout.get("series") or []
        if row.get("blocked") is not None
    ]
    if blocked:
        glyphs = "▁▂▃▄▅▆▇█"
        lo, hi = min(blocked), max(blocked)
        span = hi - lo or 1
        spark = "".join(glyphs[min(7, int((value - lo) / span * 7))] for value in blocked)
        lines.append(f"Blocked tasks over the run  {spark}  {lo:g}–{hi:g}")
    return "\n".join(lines) + "\n"


def dependency_chart(board: List[Dict[str, Any]]) -> str:
    """How much each stage has handed to the next."""
    counts = []
    for stage in board:
        if stage["id"] == "power":
            continue
        counts.append((stage["title"], len(stage["finished"])))
    return (
        "What has to exist before the next stage\n"
        "ore → refined stock → parts → a module of the copy\n"
        + _bars(counts)
    )


def load_board(path: Path) -> tuple[Dict[str, Any], List[Dict[str, Any]]]:
    try:
        data = load_log(str(path))
    except FileNotFoundError:
        data = {}
    readout = build_readout(data)
    return readout, stage_board(readout)


from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Footer, Header, Static


class ChainLine(Static):
    """One parallel chain. Clicking it selects that stage."""

    def __init__(self, text: str, stage_id: str) -> None:
        super().__init__(text, markup=False)
        self.stage_id = stage_id

    def on_click(self) -> None:
        self.app.jump_chain(self.stage_id)  # type: ignore[attr-defined]


class StageCard(Static):
    def __init__(self, stage: Dict[str, Any]) -> None:
        super().__init__()
        self.stage = stage
        self.add_class(stage["state"])

    def on_mount(self) -> None:
        self.border_title = self.stage["title"]
        self.update(f"{self.stage['state']}\n{self.stage['summary']}")

    def on_click(self) -> None:
        self.app.select_stage(self.stage["id"])  # type: ignore[attr-defined]

class ReplicatorShell(App[None]):
    """Level-1 process overview: the flow, the buffers, and one trend."""

    CSS = """
    Screen { background: #1c1612; color: #f6f1e7; }
    #map { height: 9; margin: 1 2 0 2; color: #f6f1e7; background: #1c1612; }
    #chart { height: 1fr; margin: 0 2; padding: 1 2; background: #2a241e; color: #f6f1e7; }
    StageCard {
        width: 1fr;
        height: 6;
        margin: 0 1;
        padding: 1 1;
        background: #3a332c;
        color: #f6f1e7;
        border: solid #c9bba4;
        content-align: center middle;
    }
    StageCard.blocked, StageCard.empty { background: #7d2e2a; color: #f4ecdc; }
    StageCard.working, StageCard.low { background: #8a5a32; color: #f4ecdc; }
    StageCard.selected { border: solid #f4ecdc; }
    #detail {
        height: 1fr;
        margin: 1 2;
        padding: 1 2;
        background: #2a241e;
        color: #f6f1e7;
    }
    """
    BINDINGS = [
        Binding("left", "move(-1)", "Previous"),
        Binding("right", "move(1)", "Next"),
        Binding("left_square_bracket", "step(-1)", "Back"),
        Binding("right_square_bracket", "step(1)", "Forward"),
        Binding("space", "play", "Play"),
        Binding("minus", "speed(-1)", "Slower"),
        Binding("equals", "speed(1)", "Faster"),
        Binding("n", "chapter", "Chapter"),
        Binding("s", "live", "Live step"),
        Binding("r", "reload", "Reload"),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self, log_path: Path) -> None:
        super().__init__()
        self.log_path = log_path
        self.readout: Dict[str, Any] = {}
        self.board: List[Dict[str, Any]] = []
        self.selected = 0
        self.cursor: Optional[int] = None
        self._playing = None
        self._follow = True
        self._delay = 0.18

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        yield Static(id="map", markup=False)
        yield Static(id="chart", markup=False)
        yield Vertical(id="lanes")
        yield Static(id="detail", markup=False)
        yield Footer()

    def on_mount(self) -> None:
        self.title = "Replicator"
        self.sub_title = "process overview"
        self._load()
        # The Mac app resizes Terminal after launch. Paint again once it has a size.
        self.set_timer(0.6, self._show)

    def _beats(self) -> List[Dict[str, Any]]:
        cached = getattr(self, "_story", None)
        if cached is None:
            self._story = storyboard(self.readout)
        return self._story

    def _at_cursor(self) -> tuple[Dict[str, Any], str, str]:
        beats = self._beats()
        index = len(beats) - 1 if self.cursor is None else max(0, min(self.cursor, len(beats) - 1))
        beat = beats[index]
        label = f"step {index + 1} of {len(beats)}"
        return beat["readout"], label, beat["caption"]

    def _load(self) -> None:
        self.readout, _full = load_board(self.log_path)
        self._story = None
        self.cursor = None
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
        view, label, caption = self._at_cursor()
        self.board = stage_board(view)
        if self._follow:
            beats = self._beats()
            beat_index = len(beats) - 1 if self.cursor is None else max(0, min(self.cursor or 0, len(beats) - 1))
            focus = moving_stage(self.board) or beats[beat_index].get("focus") or "power"
            for index, item in enumerate(self.board):
                if item["id"] == focus:
                    self.selected = index
                    break
        if self.selected >= len(self.board):
            self.selected = 0
        stage = self.board[self.selected]
        self.query_one("#map", Static).update(flowchart(self.board, stage["id"]))
        beats = self._beats()
        index = len(beats) - 1 if self.cursor is None else max(0, min(self.cursor or 0, len(beats) - 1))
        caption = beats[index]["caption"]
        if caption.startswith("Finished "):
            active_chain = chain_name_for(caption.replace("Finished ", "").replace(" ", "_"))
        else:
            active_chain = frontier_chain(view, stage["id"])
        at_end = self.cursor is None or index == len(beats) - 1
        status = closure_sentence(self.readout) if at_end and self._playing is None else caption
        self.query_one("#chart", Static).update(
            playhead(index, len(beats)) + "  " + status + "\n" + finish_spark(beats)
        )
        lanes = self.query_one("#lanes", Vertical)
        rows = _chain_rows(view, self.readout, active_chain)
        existing = list(lanes.query(ChainLine))
        if len(existing) != len(rows):
            for text, stage_id in rows:
                lanes.mount(ChainLine(text, stage_id))
        else:
            for widget, (text, stage_id) in zip(existing, rows):
                widget.update(text)
                widget.stage_id = stage_id
        intro = ""
        if self.readout.get("empty"):
            intro = (
                "No log is loaded. Press s to step a live factory, or r after a simulation.\n\n"
            )
        self.query_one("#detail", Static).update(intro + explain(stage))

    def jump_chain(self, stage_id: str) -> None:
        self._follow = False
        self.select_stage(stage_id)

    def _snapshot(self, factory) -> Dict[str, Any]:
        modules: Dict[str, int] = {}
        for state in factory.module_states.values():
            if not state.is_failed:
                modules[state.module_type] = modules.get(state.module_type, 0) + 1
        return {
            "final_status": {
                "time": factory.time,
                "completed_tasks": len(factory.completed_tasks),
                "active_tasks": len(factory.active_tasks),
                "blocked_tasks": len(factory.blocked_tasks),
                "modules": modules,
                "waste_total": factory.waste_stream.get_total_waste(),
            },
            "metrics": factory.metrics,
            "completed_tasks": [
                {
                    "task_id": task.task_id,
                    "output": task.output.value,
                    "quantity": task.quantity,
                    "actual_output": task.actual_output,
                    "energy_consumed": task.energy_consumed,
                    "completion_time": task.completion_time,
                }
                for task in factory.completed_tasks[-100:]
            ],
            "log_entries": factory.log_entries[-400:],
        }

    def action_live(self) -> None:
        """Step the one factory and append that moment to this same log."""
        from self_replicating_factory_sim import CONFIG, Factory

        factory = getattr(self, "_factory", None)
        if factory is None:
            config = dict(CONFIG)
            config["enable_weather"] = False
            factory = Factory(config)
            factory.queue_replication_targets()
            self._factory = factory
            target = len(self.readout.get("tasks") or [])
            steps = 0
            while len(factory.completed_tasks) < target and steps < 1500:
                factory.simulate_step(0.1)
                steps += 1
        before = len(factory.completed_tasks)
        for _step in range(40):
            factory.simulate_step(0.1)
            if len(factory.completed_tasks) > before:
                break
        report = self._snapshot(factory)
        self.log_path.write_text(json.dumps(report), encoding="utf-8")
        self.readout = build_readout(report)
        self._story = None
        self._follow = True
        self.cursor = None
        self._show()

    def action_move(self, step: int) -> None:
        if not self.board:
            return
        self._follow = False
        self.selected = (self.selected + step) % len(self.board)
        self._show()

    def action_step(self, step: int) -> None:
        beats = self._beats()
        if self.cursor is None:
            self.cursor = len(beats) - 1
        self.cursor = max(0, min(len(beats) - 1, self.cursor + step))
        self._show()

    def action_play(self) -> None:
        if self._playing is not None:
            self._playing.stop()
            self._playing = None
            return
        # Always start at the top so a finished log plays through as a run.
        self._follow = True
        self.cursor = 0
        self._show()
        self._playing = self.set_interval(self._delay, self._play_tick)

    def _play_tick(self) -> None:
        beats = self._beats()
        if self.cursor is None:
            self.cursor = 0
        if self.cursor >= len(beats) - 1:
            if self._playing is not None:
                self._playing.stop()
                self._playing = None
            self._show()
            return
        self.cursor += 1
        self._show()

    def action_speed(self, direction: int) -> None:
        steps = (0.45, 0.28, 0.18, 0.1, 0.05)
        current = min(range(len(steps)), key=lambda index: abs(steps[index] - self._delay))
        current = max(0, min(len(steps) - 1, current + direction))
        self._delay = steps[current]
        if self._playing is not None:
            self._playing.stop()
            self._playing = self.set_interval(self._delay, self._play_tick)

    def action_chapter(self) -> None:
        beats = self._beats()
        index = 0 if self.cursor is None else self.cursor
        for _title, beat_index in chapters(beats):
            if beat_index > index:
                self._follow = True
                self.cursor = beat_index
                self._show()
                return
        self.cursor = 0
        self._show()

    def action_reload(self) -> None:
        if self._playing is not None:
            self._playing.stop()
            self._playing = None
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
