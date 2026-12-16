from dataclasses import dataclass

PREPARE_ACTIVITY = "prepare_task"


@dataclass(frozen=True)
class TaskRequest:
    task_id: str
    activity_queue: str


@dataclass(frozen=True)
class TaskPreparation:
    task_id: str
    status: str = "prepared"
