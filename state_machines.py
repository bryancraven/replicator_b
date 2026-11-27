"""Explicit lifecycle transitions for the factory simulation.

Task, vehicle, module, and transport-job progress used to be free strings
and boolean flags. These tables are the only legal moves.
"""

from enum import Enum
from typing import Dict, FrozenSet, Type


class IllegalTransition(Exception):
    """Raised when a lifecycle object is moved to a state it cannot enter."""

    def __init__(self, machine: str, current: object, new: object):
        self.machine = machine
        self.current = current
        self.new = new
        super().__init__(f"{machine}: cannot transition {current} -> {new}")


class TaskStatus(str, Enum):
    QUEUED = "queued"
    ACTIVE = "active"
    COMPLETED = "completed"
    AWAITING_STORAGE = "awaiting_storage"
    BLOCKED_DEPENDENCIES = "blocked_dependencies"
    BLOCKED_MODULE = "blocked_module"
    BLOCKED_CONSTRAINTS = "blocked_constraints"
    BLOCKED_THERMAL = "blocked_thermal"
    BLOCKED_ENERGY = "blocked_energy"
    BLOCKED_RESOURCES = "blocked_resources"


class AgvStatus(str, Enum):
    IDLE = "idle"
    TRANSPORTING = "transporting"
    CHARGING = "charging"
    MAINTENANCE = "maintenance"


class ModuleActivity(str, Enum):
    IDLE = "idle"
    BUSY = "busy"
    MAINTENANCE = "maintenance"
    FAILED = "failed"


class TransportJobStatus(str, Enum):
    QUEUED = "queued"
    ACTIVE = "active"
    COMPLETED = "completed"


_BLOCKED = frozenset(
    {
        TaskStatus.BLOCKED_DEPENDENCIES,
        TaskStatus.BLOCKED_MODULE,
        TaskStatus.BLOCKED_CONSTRAINTS,
        TaskStatus.BLOCKED_THERMAL,
        TaskStatus.BLOCKED_ENERGY,
        TaskStatus.BLOCKED_RESOURCES,
    }
)

TASK_TRANSITIONS: Dict[TaskStatus, FrozenSet[TaskStatus]] = {
    TaskStatus.QUEUED: _BLOCKED | {TaskStatus.ACTIVE},
    TaskStatus.ACTIVE: frozenset({TaskStatus.COMPLETED, TaskStatus.AWAITING_STORAGE}),
    TaskStatus.AWAITING_STORAGE: frozenset({TaskStatus.COMPLETED}),
    TaskStatus.COMPLETED: frozenset(),
    TaskStatus.BLOCKED_DEPENDENCIES: frozenset({TaskStatus.QUEUED}),
    TaskStatus.BLOCKED_MODULE: frozenset({TaskStatus.QUEUED}),
    TaskStatus.BLOCKED_CONSTRAINTS: frozenset({TaskStatus.QUEUED}),
    TaskStatus.BLOCKED_THERMAL: frozenset({TaskStatus.QUEUED}),
    TaskStatus.BLOCKED_ENERGY: frozenset({TaskStatus.QUEUED}),
    TaskStatus.BLOCKED_RESOURCES: frozenset({TaskStatus.QUEUED}),
}

AGV_TRANSITIONS: Dict[AgvStatus, FrozenSet[AgvStatus]] = {
    AgvStatus.IDLE: frozenset({AgvStatus.TRANSPORTING, AgvStatus.CHARGING, AgvStatus.MAINTENANCE}),
    AgvStatus.TRANSPORTING: frozenset({AgvStatus.IDLE}),
    AgvStatus.CHARGING: frozenset({AgvStatus.IDLE, AgvStatus.MAINTENANCE}),
    AgvStatus.MAINTENANCE: frozenset({AgvStatus.IDLE}),
}

MODULE_TRANSITIONS: Dict[ModuleActivity, FrozenSet[ModuleActivity]] = {
    ModuleActivity.IDLE: frozenset({ModuleActivity.BUSY, ModuleActivity.MAINTENANCE, ModuleActivity.FAILED}),
    ModuleActivity.BUSY: frozenset(
        {ModuleActivity.IDLE, ModuleActivity.MAINTENANCE, ModuleActivity.FAILED}
    ),
    ModuleActivity.MAINTENANCE: frozenset({ModuleActivity.IDLE}),
    ModuleActivity.FAILED: frozenset(),
}

TRANSPORT_JOB_TRANSITIONS: Dict[TransportJobStatus, FrozenSet[TransportJobStatus]] = {
    TransportJobStatus.QUEUED: frozenset({TransportJobStatus.ACTIVE}),
    TransportJobStatus.ACTIVE: frozenset({TransportJobStatus.COMPLETED}),
    TransportJobStatus.COMPLETED: frozenset(),
}


def transition(machine: str, current, new, table: Dict, enum_cls: Type[Enum]):
    """Return the new state, or raise IllegalTransition.

    Staying in the current state is allowed and does not require an edge.
    String values are accepted because older call sites stored plain strings.
    """
    current_state = current if isinstance(current, enum_cls) else enum_cls(current)
    new_state = new if isinstance(new, enum_cls) else enum_cls(new)
    if current_state == new_state:
        return current_state
    allowed = table.get(current_state, frozenset())
    if new_state not in allowed:
        raise IllegalTransition(machine, current_state.value, new_state.value)
    return new_state
