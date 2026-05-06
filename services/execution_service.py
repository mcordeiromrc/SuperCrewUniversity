import json
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from models.database import Database, utc_now_iso
from services.job_registry import JobSecrets, job_registry
from services.pipeline_service import ExecutionConfig, PipelineService
from tasks.factory import STAGES


_executor = ThreadPoolExecutor(max_workers=4)
_locks: dict[str, threading.Lock] = {}


def _lock_for(execution_id: str) -> threading.Lock:
    if execution_id not in _locks:
        _locks[execution_id] = threading.Lock()
    return _locks[execution_id]


class ExecutionService:
    def __init__(self, db: Database, openrouter_base_url: str):
        self.db = db
        self.pipeline = PipelineService(db, openrouter_base_url=openrouter_base_url)

    def create_execution(
        self,
        *,
        topic: str | None,
        source_url: str | None,
        default_model: str,
        model_overrides: dict[str, str],
        openrouter_api_key: str,
        run_now: bool = True,
    ) -> str:
        execution_id = str(uuid.uuid4())
        config = {
            "topic": topic,
            "source_url": source_url,
            "default_model": default_model,
            "model_overrides": model_overrides,
        }
        global_secrets = job_registry.get_secrets("__global__")
        global_key_last4 = global_secrets.openrouter_api_key[-4:] if global_secrets and global_secrets.openrouter_api_key else None
        last4 = (openrouter_api_key[-4:] if openrouter_api_key else global_key_last4)
        self.db.insert_execution(
            {
                "id": execution_id,
                "created_at": utc_now_iso(),
                "status": "pending",
                "topic": topic,
                "source_url": source_url,
                "model_default": default_model,
                "config": config,
                "openrouter_key_last4": last4,
            }
        )
        for stage in ["research", "curate", "structure", "write", "enhance", "review", "finalize"]:
            self.db.upsert_stage(execution_id, stage, status="pending", meta_json={})

        if openrouter_api_key:
            job_registry.set_secrets(execution_id, JobSecrets(openrouter_api_key=openrouter_api_key))
        if run_now:
            self.run_async(execution_id, start_stage="research", until_stage="finalize")
        return execution_id

    def run_async(self, execution_id: str, *, start_stage: str, until_stage: str) -> None:
        lock = _lock_for(execution_id)
        if not lock.acquire(blocking=False):
            return

        exec_secrets = job_registry.get_secrets(execution_id)
        global_secrets = job_registry.get_secrets("__global__")
        global_key = (exec_secrets.openrouter_api_key if exec_secrets and exec_secrets.openrouter_api_key else "") or (
            global_secrets.openrouter_api_key if global_secrets and global_secrets.openrouter_api_key else ""
        )

        execution = self.db.get_execution(execution_id)
        if not execution:
            lock.release()
            return

        config_json = execution.get("config_json") or json.dumps(execution.get("config", {}), ensure_ascii=False)
        config_obj = json.loads(config_json)
        cfg = ExecutionConfig(
            topic=config_obj.get("topic"),
            source_url=config_obj.get("source_url"),
            default_model=config_obj.get("default_model") or execution.get("model_default") or "openai/gpt-4o-mini",
            model_overrides=config_obj.get("model_overrides") or {},
        )

        agents_needed = [s.agent_name for s in STAGES]
        keys_by_agent: dict[str, str] = {}
        missing_agents: list[str] = []
        for agent_name in agents_needed:
            s = job_registry.get_agent_secrets(agent_name)
            if s and s.openrouter_api_key:
                keys_by_agent[agent_name] = s.openrouter_api_key
            elif not global_key:
                missing_agents.append(agent_name)

        if not global_key and missing_agents:
            msg = "API key do OpenRouter ausente (global) e faltando override por agente"
            self.db.add_log(execution_id, "error", msg, data={"missing_agents": missing_agents})
            self.db.update_execution(execution_id, status="failed", finished_at=utc_now_iso(), error=msg)
            self._finalize_chat_messages(execution_id)
            lock.release()
            return

        def _run() -> None:
            try:
                self.pipeline.run(
                    execution_id=execution_id,
                    config=cfg,
                    openrouter_api_key=global_key,
                    openrouter_api_keys_by_agent=keys_by_agent,
                    start_stage=start_stage,
                    until_stage=until_stage,
                )
                self._finalize_chat_messages(execution_id)
            except Exception:
                self._finalize_chat_messages(execution_id)
                raise
            finally:
                lock.release()

        _executor.submit(_run)

    def _finalize_chat_messages(self, execution_id: str) -> None:
        execution = self.db.get_execution(execution_id)
        if not execution:
            return
        chat_cfg = (execution.get("config") or {}).get("chat") or {}
        assistant_msg_id = chat_cfg.get("assistant_msg_id")
        if not assistant_msg_id:
            return

        status = execution.get("status")
        if status == "completed":
            final_stage = self.db.get_stage(execution_id, "finalize") or {}
            output = final_stage.get("output_text") or ""
            gdoc_url = None
            meta = final_stage.get("meta") if isinstance(final_stage, dict) else None
            if isinstance(meta, dict):
                gdoc = meta.get("google_docs")
                if isinstance(gdoc, dict):
                    gdoc_url = gdoc.get("url")
            if gdoc_url:
                content = f"Google Docs: {gdoc_url}\n\n{output}" if output else f"Google Docs: {gdoc_url}"
            else:
                content = output or "Execução concluída, mas sem output final."
        elif status == "failed":
            content = f"Falha na execução: {execution.get('error') or 'erro desconhecido'}"
        else:
            return

        try:
            self.db.update_chat_message(int(assistant_msg_id), content)
        except Exception:
            return

    def update_secrets(self, execution_id: str, openrouter_api_key: str) -> None:
        job_registry.set_secrets(execution_id, JobSecrets(openrouter_api_key=openrouter_api_key))
        last4 = openrouter_api_key[-4:] if openrouter_api_key else None
        self.db.update_execution(execution_id, openrouter_key_last4=last4)

    def reset_stage(self, execution_id: str, stage: str) -> None:
        self.db.upsert_stage(
            execution_id,
            stage,
            status="pending",
            started_at=None,
            finished_at=None,
            input_text=None,
            output_text=None,
            meta_json={},
            duration_ms=None,
            tokens_prompt=None,
            tokens_completion=None,
            tokens_total=None,
            cost_usd=None,
        )

    def reset_from_stage(self, execution_id: str, stage: str) -> None:
        stages = ["research", "curate", "structure", "write", "enhance", "review", "finalize"]
        if stage not in stages:
            return
        start = stages.index(stage)
        for s in stages[start:]:
            self.reset_stage(execution_id, s)
