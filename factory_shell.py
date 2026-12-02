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
                samples = [
                    float(row["battery"])
                    for row in series
                    if row.get("battery") is not None
                ]
                flat = len(samples) >= 2 and max(samples) - min(samples) < 1
                short = any("energy" in str(note.get("message") or "").lower() for note in notes["power"])
                if flat and short:
                    state, summary = "flat", f"Battery {battery:g} kWh, short of energy"
                elif flat:
                    state, summary = "flat", f"Battery {battery:g} kWh, held flat"
                else:
                    state, summary = "charged", f"Battery {battery:g} kWh"
        else:
            done = bool(finished[key])
            blocked = bool(notes[key]) and not done
            standing = any(int(item.get("ready") or 0) > 0 for item in machines[key])
            if blocked:
                state, summary = "blocked", "Blocked"
            elif done:
                state = "done"
                summary = f"{len(finished[key])} finished"
                if notes[key]:
                    summary += ", still blocked"
            elif not work_started and active:
                state, summary = "working", "In progress"
                work_started = True
            elif standing:
                state = "ready"
                summary = "Station is up. No module built yet." if key == "copy" else "Station is up"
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
                f"  {_hours(task.get('finished'))} h  {plain(task.get('output'))}  "
                f"made {_amount(task.get('actual'))}, order {_amount(task.get('quantity'))}"
            )
        lines.append("")
    if stage["notes"]:
        lines.append("Why it stopped")
        for note in stage["notes"][-6:]:
            hour = note.get("hour")
            try:
                hour = f"{float(hour):.1f}"
            except (TypeError, ValueError):
                hour = str(hour)
            message = str(note.get("message") or "")
            output = _blocked_output(message)
            reason = _block_reason(message) or message
            detail = f"{plain(output)}: {reason}" if output else reason
            lines.append(f"  {hour} h  {plain(detail)}")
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


def _amount(value: Any) -> str:
    """Short quantity for the detail pane."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if abs(number) >= 100:
        return f"{number:.0f}"
    if abs(number) >= 1:
        return f"{number:.1f}"
    if abs(number) >= 0.001:
        return f"{number:.3f}"
    return f"{number:.2g}"


def _hours(value: Any) -> str:
    try:
        return f"{float(value):.1f}"
    except (TypeError, ValueError):
        return str(value)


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
        filled = min(inner, len(stage.get("finished") or []))
        meter = ("█" * filled + "░" * (inner - filled))[:inner]
        titles.append(f"{side} {stage['title'][:inner].ljust(inner)} {side}")
        states.append(f"{side} {meter} {side}")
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


def _reaches_module(node: str, consumers: Dict[str, List[str]], blocked: set) -> bool:
    """True when some later recipe from this step is a module of the copy."""
    frontier = [node]
    seen = set(blocked)
    seen.add(node)
    for _depth in range(6):
        nxt: List[str] = []
        for current in frontier:
            for item in consumers.get(current, []):
                if item in seen:
                    continue
                if item.endswith("_module"):
                    return True
                seen.add(item)
                nxt.append(item)
        frontier = nxt
        if not frontier:
            return False
    return False


def chains_from_recipes() -> tuple:
    """One lane per raw material, walked forward until a copy module or the path ends."""
    from collections import defaultdict
    from self_replicating_factory_sim import RECIPES

    consumers: Dict[str, List[str]] = defaultdict(list)
    roots = []
    for recipe in RECIPES:
        name = recipe.output.value
        if not recipe.inputs and not name.endswith(("_firmware", "_model", "_system")):
            roots.append(name)
        for item in recipe.inputs:
            consumers[item.value].append(name)
    lanes = []
    for ore in roots:
        path = [ore]
        seen = {ore}
        node = ore
        stem = "" if ore == "plc_program" else ore.replace("_ore", "")
        for _step in range(5):
            nxt = [item for item in consumers[node] if item not in seen]
            if not nxt:
                break

            def rank(item: str, stem: str = stem, seen: set = seen) -> tuple:
                leads = 0 if item.endswith("_module") or _reaches_module(item, consumers, seen) else 1
                return (
                    leads,
                    0 if item.endswith("_module") else 1,
                    0 if stem and stem in item else 1,
                    0 if item.startswith("pure_") else 1,
                    len(item),
                    item,
                )

            nxt.sort(key=rank)
            node = nxt[0]
            seen.add(node)
            path.append(node)
            if node.endswith("_module"):
                break
        title = "Software" if ore == "plc_program" else ore.replace("_ore", "").replace("_", " ").title()
        lanes.append((title, tuple(path)))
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


def _open_step(steps: tuple, done: set) -> Optional[str]:
    """The next step on a lane, once the step to its left is finished."""
    for index, step in enumerate(steps):
        if step in done:
            continue
        if index > 0 and steps[index - 1] not in done:
            return None
        return step
    return None


def focus_step(readout: Dict[str, Any]) -> Optional[tuple]:
    """The first open step in chain order, and the lane it sits on."""
    done = _done_names(readout)
    for name, steps in current_chains():
        step = _open_step(steps, done)
        if step:
            return name, step
    return None


def _cell(step: str, done: set, later: set, have_final: bool) -> str:
    """██ finished, ▒▒ finishes later in this run, ░░ still open."""
    label = plain(step)[:16].ljust(16)
    if step in done:
        mark = "██"
    elif have_final and step in later:
        mark = "▒▒"
    else:
        mark = "░░"
    return f"{mark} {label}"


def _paint(step: str, done: set, later: set, have_final: bool, hot: bool) -> str:
    """The same cell, colored so finished, later, and open steps read apart."""
    label = plain(step)[:18]
    label = label + ("\u00a0" * (18 - len(label)))
    if hot:
        style = "bold #fff8f2 on #8f3d32"
    elif step in done:
        style = "#1a120c on #d4894c"
    elif have_final and step in later:
        style = "#f3ecdf on #6b4a32"
    else:
        style = "#b3a394 on #2c261f"
    return f"[{style}]\u00a0{label}\u00a0[/]"


def chain_view(
    readout: Dict[str, Any],
    final: Optional[Dict[str, Any]] = None,
    active: Optional[str] = None,
) -> str:
    """Parallel lanes. A step waits on the block to its left."""
    done = _done_names(readout)
    later = _done_names(final) - done if final else set()
    have_final = final is not None
    lines = ["Lanes run together. A step waits on the block to its left.", ""]
    for name, steps in current_chains():
        opening = _open_step(steps, done)
        parts = []
        for step in steps:
            cell = _cell(step, done, later, have_final)
            if name == active and step == opening:
                cell += " ◀ you are here"
            parts.append(cell)
        lines.append(f"{name:<12}" + " → ".join(parts))
    return "\n".join(lines)


def _chain_rows(readout: Dict[str, Any], final: Optional[Dict[str, Any]], active: Optional[str]):
    """Colored text and stage id for each clickable chain."""
    done = _done_names(readout)
    later = _done_names(final) - done if final else set()
    have_final = final is not None
    rows = []
    for name, steps in current_chains():
        opening = _open_step(steps, done)
        hot = name == active
        parts = [
            _paint(step, done, later, have_final, hot and step == opening) for step in steps
        ]
        style = "bold #e0a15a" if hot else "#f3ecdf"
        text = f"[{style}]{name:<12}[/]" + "[#6b5e52]→[/]".join(parts)
        if hot and opening:
            text += " [#e0a15a]◀ you are here[/]"
        rows.append((text, output_stage(opening or steps[0]), hot, name))
    return rows


def _block_reason(message: str) -> str:
    if " blocked - " not in message:
        return ""
    return message.split(" blocked - ", 1)[1].strip().rstrip(".")


def _blocked_output(message: str) -> str:
    """task_00443_copper_wire blocked -> copper_wire."""
    head = message.split(" blocked", 1)[0]
    token = head.split()[-1] if head else ""
    parts = token.split("_", 2)
    if len(parts) == 3 and parts[0] == "task":
        return parts[2]
    return ""


def closure_sentence(readout: Dict[str, Any]) -> str:
    """One line: the copy closed, or the first unfinished step and its chain."""
    done = _done_names(readout)
    built = [name for name in done if name.endswith("_module")]
    if built:
        return f"The copy closed. {plain(built[0])} is built."
    found = focus_step(readout)
    if not found:
        return "The copy did not close. No module has been built."
    name, step = found
    reason = ""
    latest = ""
    latest_output = ""
    for note in reversed(readout.get("notes") or []):
        message = str(note.get("message") or "")
        short = _block_reason(message)
        if short and not latest:
            latest = short
            latest_output = _blocked_output(message)
        if step in message.replace(" ", "_") or plain(step) in message:
            if short:
                reason = " It is blocked: " + short + "."
            break
    if not reason and latest:
        if latest_output:
            reason = f" {plain(latest_output)} is blocked: {latest}."
        else:
            reason = " Latest block: " + latest + "."
    budget = readout.get("energy_budget") or {}
    try:
        idle = float(budget.get("idle_kw"))
        solar = float(budget.get("average_solar_kw"))
    except (TypeError, ValueError):
        idle = solar = 0.0
    if idle > solar and "energy" in (reason + latest).lower():
        reason += f" Idle draw is {idle:.0f} kW and average solar is {solar:.0f} kW."
    return (
        f"The copy did not close. {plain(step)} has not been finished, "
        f"on the {name} chain.{reason}"
    )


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
    glyphs = " .:-=+*#"
    peak = max(counts) or 1
    return "".join(glyphs[min(7, int(value / peak * 7))] for value in counts)


def _sample(values: List[float], count: int) -> List[float]:
    if count <= 0 or not values:
        return []
    if len(values) <= count:
        return list(values)
    picked = []
    for index in range(count):
        start = int(index * len(values) / count)
        end = max(start + 1, int((index + 1) * len(values) / count))
        chunk = values[start:end]
        picked.append(sum(chunk) / len(chunk))
    return picked


def _series_numbers(series: List[Dict[str, Any]], key: str) -> List[float]:
    numbers = []
    for row in series:
        value = row.get(key)
        if value is None:
            continue
        try:
            numbers.append(float(value))
        except (TypeError, ValueError):
            continue
    return numbers


def _until_quiet(series: List[Dict[str, Any]]) -> tuple:
    """Drop the long flat tail so the picture is the part that moves."""
    if len(series) < 3:
        return series, False
    last = 0
    previous = None
    for index, row in enumerate(series):
        try:
            stamp = (
                round(float(row.get("battery") or 0), 2),
                round(float(row.get("completed") or 0), 2),
                round(float(row.get("blocked") or 0), 2),
            )
        except (TypeError, ValueError):
            stamp = None
        if stamp != previous:
            last = index
            previous = stamp
    if last >= len(series) - 2:
        return series, False
    return series[: last + 2], True


def trend_picture(now: List[Dict[str, Any]], full: List[Dict[str, Any]], width: int = 64):
    """Three traces. Dim blocks are later in the run. Bright blocks are already played."""
    from rich.console import Group
    from rich.text import Text

    width = max(8, width)
    full = list(full or now)
    full, clipped = _until_quiet(full)
    if clipped and full:
        try:
            last_hour = float(full[-1].get("hour") or 0)
        except (TypeError, ValueError):
            last_hour = 0.0
        now = [
            row for row in now
            if float(row.get("hour") or 0) <= last_hour + 1e-6
        ]

    def columns(series: List[Dict[str, Any]], key: str) -> List[float]:
        return _sample(_series_numbers(series, key), width)

    def stack(full_values: List[float], seen: int, scale: float, fill: str, ghost: str, levels: int = 1):
        """One row. The glyph height is the value, so the trace cannot cover the chains."""
        line = Text()
        glyphs = " ▂▄▆█"
        if not full_values or scale <= 0:
            return [line]
        for index, value in enumerate(full_values):
            frac = max(0.0, min(1.0, value / scale))
            glyph = glyphs[min(4, int(round(frac * 4)))]
            if glyph == " ":
                line.append(" ")
            else:
                line.append(glyph, fill if index < seen else ghost)
        return [line]

    def seen_columns(key: str) -> int:
        full_count = len(_series_numbers(full, key))
        now_count = len(_series_numbers(now, key))
        if full_count <= 0:
            return 0
        return max(0, min(width, int(round(width * now_count / full_count))))

    battery = columns(full, "battery")
    finished = columns(full, "completed")
    blocked = columns(full, "blocked")
    battery_now = _series_numbers(now, "battery")
    finished_now = _series_numbers(now, "completed")
    blocked_now = _series_numbers(now, "blocked")
    parts = []
    if battery:
        flat = max(battery) - min(battery) < 1
        if battery_now:
            label = f"Battery {battery_now[-1]:.0f} kWh"
            if flat:
                label += ", held flat"
        else:
            label = "Battery, nothing played yet"
        parts.append(Text(label, style="#e0a15a"))
        scale = (max(battery) / 0.45) if flat and max(battery) else (max(battery) or 1)
        parts.extend(stack(battery, seen_columns("battery"), scale, "#e0a15a", "#4a3c30"))
    else:
        parts.append(Text("Battery has no samples yet", style="#e0a15a"))
    if finished:
        last = finished_now[-1] if finished_now else 0
        parts.append(Text(f"Finished {last:.0f}", style="#f3ecdf"))
        parts.extend(stack(finished, seen_columns("completed"), max(finished) or 1, "#f3ecdf", "#3f3832"))
    if blocked:
        last = blocked_now[-1] if blocked_now else 0
        parts.append(Text(f"Blocked {last:.0f}", style="#e07a62"))
        parts.extend(stack(blocked, seen_columns("blocked"), max(blocked) or 1, "#e07a62", "#4a332e"))
    if not parts:
        return Text("The trend fills in as the run plays.", style="#b3a394")
    return Group(*parts)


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
    status = data.get("final_status") or {}
    config = data.get("config") or {}
    try:
        capacity = float(status.get("battery_capacity_kwh") or config.get("battery_capacity_kwh") or 0)
    except (TypeError, ValueError):
        capacity = 0
    readout["battery_capacity"] = capacity or None
    readout["energy_budget"] = {
        "idle_kw": status.get("idle_kw"),
        "average_solar_kw": status.get("average_solar_kw"),
    }
    return readout, stage_board(readout)


from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Footer, Header, Static


class ChainLine(Static):
    """One parallel chain. Clicking it selects that stage."""

    def __init__(self, text: str, stage_id: str, chain_name: str = "") -> None:
        super().__init__(text, markup=True)
        self.stage_id = stage_id
        self.chain_name = chain_name

    def on_click(self) -> None:
        self.app.pin_chain(self.chain_name, self.stage_id)  # type: ignore[attr-defined]


class StageFace(Static):
    """One chapter of the plant. The copper border is the chapter you are reading."""

    def __init__(self, stage_id: str) -> None:
        super().__init__("", id=f"stage-{stage_id}", markup=False)
        self.stage_id = stage_id

    def on_click(self) -> None:
        self.app.select_stage(self.stage_id)  # type: ignore[attr-defined]


def _meter(fill: float, cells: int = 10) -> str:
    filled = max(0, min(cells, int(round(cells * max(0.0, min(1.0, fill))))))
    return "█" * filled + "·" * (cells - filled)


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
    Screen { background: #14110e; color: #f3ecdf; }
    #stages { height: 7; margin: 1 1 0 1; }
    StageFace {
        width: 1fr;
        height: 100%;
        margin: 0 1;
        padding: 0 1;
        background: #241c16;
        color: #f3ecdf;
        border: solid #4a3f36;
    }
    StageFace.done, StageFace.ready, StageFace.charged { background: #2c261f; }
    StageFace.working { background: #3f321c; color: #f6e7c8; }
    StageFace.low, StageFace.empty, StageFace.flat { background: #4a3020; color: #f6e4cc; }
    StageFace.blocked { background: #4a2420; color: #f6e4dc; }
    StageFace.here { border: double #e0a15a; background: #3a2a1c; }
    #chart { height: 4; margin: 0 2; color: #f3ecdf; background: #14110e; }
    #trends { height: 8; margin: 0 2; padding: 0 1; background: #1c1612; color: #f3ecdf; }
    #lanes { height: auto; max-height: 14; margin: 1 2 0 2; background: #1c1612; }
    ChainLine { height: 1; }
    ChainLine.hot { background: #2a2118; }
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
        margin: 0 2 1 2;
        padding: 1 2;
        background: #241c16;
        color: #f3ecdf;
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
        self.pinned_chain: Optional[str] = None
        self._delay = 0.18

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        yield Horizontal(
            StageFace("power"),
            StageFace("dig"),
            StageFace("refine"),
            StageFace("make"),
            StageFace("copy"),
            id="stages",
        )
        yield Static(id="chart", markup=True)
        yield Static(id="trends", markup=False)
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

    def _paint_stages(self, view: Dict[str, Any], marked_step: Optional[str], reveal_end: bool) -> None:
        """Color each chapter and draw a meter. One chapter carries the open step."""
        battery_values = _series_numbers(view.get("series") or [], "battery")
        battery = battery_values[-1] if battery_values else None
        flat = len(battery_values) >= 2 and max(battery_values) - min(battery_values) < 1
        short = reveal_end and any(
            "energy" in str(note.get("message") or "").lower()
            for note in (view.get("notes") or [])
        )
        counts = [
            len(stage.get("finished") or [])
            for stage in self.board
            if stage["id"] != "power"
        ]
        peak = max(counts) if any(counts) else 1
        done = _done_names(view)
        selected_id = self.board[self.selected]["id"] if self.board else ""
        for stage in self.board:
            face = self.query_one(f"#stage-{stage['id']}", StageFace)
            word = stage["state"]
            classes = [stage["state"]]
            summary = stage["summary"]
            if stage["id"] == "power":
                if battery is None:
                    meter = _meter(0)
                    summary = "No charge recorded"
                elif flat:
                    word = "flat"
                    classes = ["flat"]
                    meter = _meter(0.45)
                    summary = f"{battery:.0f} kWh, short of energy" if short else f"{battery:.0f} kWh, held flat"
                else:
                    peak_charge = max(battery_values) if battery_values else battery
                    meter = _meter(0 if not peak_charge else battery / peak_charge)
                    summary = f"{battery:.0f} kWh"
            else:
                count = len(stage.get("finished") or [])
                meter = _meter(0 if peak <= 0 else count / peak)
                if (
                    marked_step
                    and stage["id"] == selected_id
                    and output_stage(marked_step) == stage["id"]
                ):
                    summary = plain(marked_step)
                    if marked_step not in done:
                        word = "open"
                        classes = ["working"]
            if stage["id"] == selected_id:
                classes.append("here")
            face.set_classes(" ".join(classes))
            face.update(f"{stage['title']}\n{word}\n{meter}\n{summary}")

    def _show(self) -> None:
        view, label, caption = self._at_cursor()
        self.board = stage_board(view)
        if self.selected >= len(self.board):
            self.selected = 0
        beats = self._beats()
        index = len(beats) - 1 if self.cursor is None else max(0, min(self.cursor or 0, len(beats) - 1))
        caption = beats[index]["caption"]
        opening = focus_step(view)
        finished_name = ""
        if caption.startswith("Finished "):
            finished_name = caption.replace("Finished ", "").replace(" ", "_")
        at_end = self.cursor is None or index == len(beats) - 1
        if at_end and self._playing is None and opening:
            active_chain, here_step = opening
            focus_stage = output_stage(here_step)
        elif finished_name:
            focus_stage = output_stage(finished_name)
            lane = chain_name_for(finished_name)
            active_chain, here_step = (lane, finished_name) if lane else (None, None)
        elif opening and beats[index].get("caption") != "Run starts. Nothing has moved yet.":
            active_chain, here_step = opening
            focus_stage = output_stage(here_step)
        else:
            active_chain, here_step = None, None
            focus_stage = beats[index].get("focus") or "power"
        if self._follow:
            self.pinned_chain = None
        elif self.pinned_chain:
            steps = dict(current_chains()).get(self.pinned_chain)
            if steps:
                active_chain = self.pinned_chain
                here_step = _open_step(steps, _done_names(view)) or steps[-1]
                focus_stage = output_stage(here_step)
        if self._follow:
            for item_index, item in enumerate(self.board):
                if item["id"] == focus_stage:
                    self.selected = item_index
                    break
        stage = self.board[self.selected]
        reveal_end = at_end and self._playing is None
        marked = here_step if stage["id"] == focus_stage else None
        self._paint_stages(view, marked, reveal_end)
        status = closure_sentence(self.readout) if reveal_end else caption
        if reveal_end:
            kept, clipped = _until_quiet(list(self.readout.get("series") or []))
            if clipped and kept:
                status += (
                    f" Traces move until {float(kept[-1].get('hour') or 0):.0f} h,"
                    f" then sit until {float((self.readout.get('series') or kept)[-1].get('hour') or 0):.0f} h."
                )
        self.query_one("#chart", Static).update(
            f"[#e0a15a]{playhead(index, len(beats))}[/]\n{status}"
        )
        picture = trend_picture(
            view.get("series") or [],
            self.readout.get("series") or [],
            max(24, self.size.width - 4),
        )
        self.query_one("#trends", Static).update(picture)
        lanes = self.query_one("#lanes", Vertical)
        rows = _chain_rows(view, self.readout, active_chain)
        existing = list(lanes.query(ChainLine))
        if len(existing) != len(rows):
            for text, stage_id, hot, chain_name in rows:
                line = ChainLine(text, stage_id, chain_name)
                if hot:
                    line.add_class("hot")
                lanes.mount(line)
        else:
            for widget, (text, stage_id, hot, chain_name) in zip(existing, rows):
                widget.update(text)
                widget.stage_id = stage_id
                widget.chain_name = chain_name
                widget.set_class(hot, "hot")
        intro = ""
        if self.readout.get("empty"):
            intro = (
                "No log is loaded. Press s to step a live factory, or r after a simulation.\n\n"
            )
        body = explain(stage)
        if (
            marked
            and output_stage(marked) == stage["id"]
            and marked not in _done_names(view)
        ):
            lines = body.splitlines()
            lines[0] = f"{stage['title']} is open."
            if len(lines) > 1:
                lines[1] = f"{plain(marked)} has not been finished."
            body = "\n".join(lines)
        self.query_one("#detail", Static).update(intro + body)

    def jump_chain(self, stage_id: str) -> None:
        self._follow = False
        self.select_stage(stage_id)

    def pin_chain(self, chain_name: str, stage_id: str) -> None:
        """Keep the marker on the lane that was clicked."""
        self._follow = False
        self.pinned_chain = chain_name or None
        self.select_stage(stage_id)

    def _snapshot(self, factory) -> Dict[str, Any]:
        modules: Dict[str, int] = {}
        for state in factory.module_states.values():
            if not state.is_failed:
                modules[state.module_type] = modules.get(state.module_type, 0) + 1
        return {
            "config": {
                "battery_capacity_kwh": factory.config.get("battery_capacity_kwh"),
            },
            "final_status": {
                "time": factory.time,
                "completed_tasks": len(factory.completed_tasks),
                "active_tasks": len(factory.active_tasks),
                "blocked_tasks": len(factory.blocked_tasks),
                "modules": modules,
                "waste_total": factory.waste_stream.get_total_waste(),
                "battery_charge_kwh": factory.energy_system.battery_charge_kwh,
                "battery_capacity_kwh": factory.energy_system.battery_capacity_kwh,
                **factory.energy_budget(),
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
        status = report.get("final_status") or {}
        self.readout["battery_capacity"] = status.get("battery_capacity_kwh")
        self.readout["energy_budget"] = {
            "idle_kw": status.get("idle_kw"),
            "average_solar_kw": status.get("average_solar_kw"),
        }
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
        index = len(beats) - 1 if self.cursor is None else self.cursor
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
