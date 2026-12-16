import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    address: str = "127.0.0.1:7233"
    namespace: str = "default"
    queue_prefix: str = "prprdk"
    workflow_slots: int = 8
    activity_slots: int = 4

    @property
    def workflow_queue(self) -> str:
        return f"{self.queue_prefix}-workflows"

    @property
    def activity_queue(self) -> str:
        return f"{self.queue_prefix}-activities"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            address=setting("PRPRDK_TEMPORAL_ADDRESS", cls.address),
            namespace=setting("PRPRDK_TEMPORAL_NAMESPACE", cls.namespace),
            queue_prefix=setting("PRPRDK_TEMPORAL_QUEUE_PREFIX", cls.queue_prefix),
            workflow_slots=slots(
                "PRPRDK_TEMPORAL_WORKFLOW_SLOTS", cls.workflow_slots, 2
            ),
            activity_slots=slots(
                "PRPRDK_TEMPORAL_ACTIVITY_SLOTS", cls.activity_slots, 1
            ),
        )


def setting(name: str, default: str) -> str:
    value = os.getenv(name, default).strip()
    if not value:
        raise ValueError(f"{name} must be nonempty")
    return value


def slots(name: str, default: int, minimum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        raise ValueError(f"{name} must be an integer") from None
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    return value
