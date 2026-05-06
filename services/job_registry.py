import threading
from dataclasses import dataclass


@dataclass
class JobSecrets:
    openrouter_api_key: str


class JobRegistry:
    def __init__(self):
        self._lock = threading.Lock()
        self._secrets_by_execution: dict[str, JobSecrets] = {}

    def set_secrets(self, execution_id: str, secrets: JobSecrets) -> None:
        with self._lock:
            self._secrets_by_execution[execution_id] = secrets

    def get_secrets(self, execution_id: str) -> JobSecrets | None:
        with self._lock:
            return self._secrets_by_execution.get(execution_id)

    def clear_secrets(self, execution_id: str) -> None:
        with self._lock:
            self._secrets_by_execution.pop(execution_id, None)

    def set_agent_secrets(self, agent_name: str, secrets: JobSecrets) -> None:
        self.set_secrets(f"__agent__{agent_name}", secrets)

    def get_agent_secrets(self, agent_name: str) -> JobSecrets | None:
        return self.get_secrets(f"__agent__{agent_name}")

    def clear_agent_secrets(self, agent_name: str) -> None:
        self.clear_secrets(f"__agent__{agent_name}")


job_registry = JobRegistry()
