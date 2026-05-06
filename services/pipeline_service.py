import json
import os
import time
from dataclasses import dataclass
from typing import Any, Callable

import requests
from crewai import Crew, Process

from agents.factory import build_agent
from models.database import Database, utc_now_iso
from services.llm_service import LLMConfig, build_llm
from services.prompt_service import PromptService
from tasks.factory import STAGES, stage_by_name
from tools.crewai_tools import mcp_fetch_url, mcp_web_search, safe_json_loads
from tools.mcp_client import MCPStdioToolClient


@dataclass(frozen=True)
class ExecutionConfig:
    topic: str | None
    source_url: str | None
    default_model: str
    model_overrides: dict[str, str]


def _pick_model(agent_name: str, config: ExecutionConfig) -> str:
    override = config.model_overrides.get(agent_name)
    return override or config.default_model


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False, indent=2)
    except Exception:
        return str(value)


def _build_stage_input(db: Database, execution_id: str, stage: str, topic: str | None, source_url: str | None) -> str:
    if stage == "research":
        parts = []
        if topic:
            parts.append(f"Tema: {topic}")
        if source_url:
            parts.append(f"Link: {source_url}")
        parts.append("Instrução: pesquise e traga fontes com notas.")
        return "\n".join(parts)

    prev = db.get_stage(execution_id, STAGE_PREV[stage])
    prev_out = prev["output_text"] if prev else ""

    if stage in {"curate", "structure"}:
        return prev_out or ""

    if stage == "write":
        structure = db.get_stage(execution_id, "structure")
        curate = db.get_stage(execution_id, "curate")
        return "\n\n".join(
            [
                "ESTRUTURA (JSON):",
                (structure["output_text"] if structure else "") or "",
                "FONTES CURADAS (JSON):",
                (curate["output_text"] if curate else "") or "",
            ]
        ).strip()

    if stage == "enhance":
        write = db.get_stage(execution_id, "write")
        return (write["output_text"] if write else "") or ""

    if stage == "review":
        enhance = db.get_stage(execution_id, "enhance")
        return (enhance["output_text"] if enhance else "") or ""

    if stage == "finalize":
        enhance = db.get_stage(execution_id, "enhance")
        review = db.get_stage(execution_id, "review")
        curate = db.get_stage(execution_id, "curate")
        return "\n\n".join(
            [
                "TEXTO (Markdown):",
                (enhance["output_text"] if enhance else "") or "",
                "REVIEW (JSON):",
                (review["output_text"] if review else "") or "",
                "FONTES CURADAS (JSON):",
                (curate["output_text"] if curate else "") or "",
            ]
        ).strip()

    return prev_out or ""


STAGE_PREV: dict[str, str] = {
    "curate": "research",
    "structure": "curate",
    "write": "structure",
    "enhance": "write",
    "review": "enhance",
    "finalize": "review",
}


class PipelineService:
    def __init__(self, db: Database, openrouter_base_url: str):
        self.db = db
        self.openrouter_base_url = openrouter_base_url

    def run(
        self,
        *,
        execution_id: str,
        config: ExecutionConfig,
        openrouter_api_key: str,
        openrouter_api_keys_by_agent: dict[str, str] | None = None,
        start_stage: str = "research",
        until_stage: str = "finalize",
        on_stage_end: Callable[[str], None] | None = None,
    ) -> None:
        start_index = next(i for i, s in enumerate(STAGES) if s.stage == start_stage)
        end_index = next(i for i, s in enumerate(STAGES) if s.stage == until_stage)
        selected = STAGES[start_index : end_index + 1]

        self.db.update_execution(execution_id, status="running", started_at=utc_now_iso(), error=None)
        self.db.add_log(execution_id, "info", "Execução iniciada", data={"start_stage": start_stage, "until_stage": until_stage})

        self._openrouter_preflight(execution_id, openrouter_api_key, openrouter_api_keys_by_agent or {})

        for stage_spec in selected:
            agent_key = (openrouter_api_keys_by_agent or {}).get(stage_spec.agent_name) or openrouter_api_key
            self._run_stage(execution_id, stage_spec.stage, config, agent_key)
            if on_stage_end:
                on_stage_end(stage_spec.stage)

        if until_stage == "finalize":
            self._export_google_docs_if_configured(execution_id, config)

        self.db.update_execution(execution_id, status="completed", finished_at=utc_now_iso())
        self.db.add_log(execution_id, "info", "Execução concluída")

    def _openrouter_preflight(self, execution_id: str, global_key: str, keys_by_agent: dict[str, str]) -> None:
        base = (self.openrouter_base_url or "").rstrip("/")
        url = f"{base}/models"
        try:
            checks: list[tuple[str, str]] = []
            if global_key:
                checks.append(("__global__", global_key))
            for agent_name, k in (keys_by_agent or {}).items():
                if k:
                    checks.append((agent_name, k))

            seen: set[str] = set()
            for who, key in checks:
                if key in seen:
                    continue
                seen.add(key)

                resp = requests.get(url, headers={"Authorization": f"Bearer {key}"}, timeout=10)
                if resp.status_code in {401, 403}:
                    msg = f"OpenRouter auth falhou (status {resp.status_code})"
                    self.db.add_log(
                        execution_id,
                        "error",
                        "openrouter_preflight_failed",
                        data={"who": who, "status_code": resp.status_code, "error": msg},
                    )
                    raise RuntimeError(msg)
                if resp.status_code >= 400:
                    self.db.add_log(
                        execution_id,
                        "warning",
                        "openrouter_preflight_failed",
                        data={"who": who, "status_code": resp.status_code, "error": f"OpenRouter respondeu {resp.status_code}"},
                    )
                else:
                    self.db.add_log(execution_id, "info", "openrouter_preflight_ok", data={"who": who, "status_code": resp.status_code})
        except requests.RequestException as e:
            self.db.add_log(execution_id, "error", "openrouter_preflight_failed", data={"who": "__network__", "error": str(e)})
            raise RuntimeError(f"Falha de rede ao conectar no OpenRouter: {e}") from e

    def _run_stage(self, execution_id: str, stage: str, config: ExecutionConfig, openrouter_api_key: str) -> None:
        stage_spec = stage_by_name(stage)
        prompt_service = PromptService(self.db)
        prompt = prompt_service.get_latest(stage_spec.agent_name)

        model = _pick_model(stage_spec.agent_name, config)
        llm = build_llm(LLMConfig(base_url=self.openrouter_base_url, api_key=openrouter_api_key, model=model))

        logs: list[dict[str, Any]] = []

        def step_callback(step: Any) -> None:
            payload = {"step": _as_text(step)[:4000]}
            logs.append(payload)
            self.db.add_log(
                execution_id,
                "debug",
                "step",
                stage_name=stage,
                agent_name=stage_spec.agent_name,
                data=payload,
            )

        tools = []
        if stage == "research":
            tools = [mcp_web_search, mcp_fetch_url]

        agent = build_agent(
            stage_spec.agent_name,
            llm=llm,
            prompt_text=prompt["prompt_text"],
            tools=tools,
            step_callback=step_callback,
        )

        input_text = _build_stage_input(self.db, execution_id, stage, config.topic, config.source_url)
        task = __import__("tasks.factory", fromlist=["build_task"]).build_task(
            stage_spec,
            agent=agent,
            input_text=input_text,
            topic=config.topic,
            source_url=config.source_url,
        )

        self.db.upsert_stage(
            execution_id,
            stage,
            status="running",
            started_at=utc_now_iso(),
            input_text=input_text,
            output_text=None,
            model_used=model,
            prompt_version_id=prompt["id"],
            meta_json={"agent": stage_spec.agent_name, "label": stage_spec.label},
        )
        self.db.add_log(
            execution_id,
            "info",
            "stage_start",
            stage_name=stage,
            agent_name=stage_spec.agent_name,
            data={"model": model, "prompt_version_id": prompt["id"]},
        )

        start = time.perf_counter()
        try:
            crew = Crew(
                agents=[agent],
                tasks=[task],
                process=Process.sequential,
                verbose=True,
            )
            result = crew.kickoff()
            duration_ms = (time.perf_counter() - start) * 1000.0
            output_text = _as_text(result)

            token_usage = {}
            if hasattr(result, "token_usage"):
                token_usage = getattr(result, "token_usage") or {}

            if hasattr(result, "raw") and isinstance(getattr(result, "raw"), str):
                output_text = getattr(result, "raw")

            meta = {
                "agent": stage_spec.agent_name,
                "label": stage_spec.label,
                "token_usage": token_usage,
            }

            parsed = safe_json_loads(output_text)
            if isinstance(parsed, dict):
                meta["parsed"] = parsed

            self.db.upsert_stage(
                execution_id,
                stage,
                status="completed",
                finished_at=utc_now_iso(),
                output_text=output_text,
                duration_ms=duration_ms,
                tokens_prompt=token_usage.get("prompt_tokens") if isinstance(token_usage, dict) else None,
                tokens_completion=token_usage.get("completion_tokens") if isinstance(token_usage, dict) else None,
                tokens_total=token_usage.get("total_tokens") if isinstance(token_usage, dict) else None,
                meta_json=meta,
            )
            self.db.add_log(
                execution_id,
                "info",
                "stage_end",
                stage_name=stage,
                agent_name=stage_spec.agent_name,
                data={"duration_ms": duration_ms, "model": model},
            )
        except Exception as e:
            duration_ms = (time.perf_counter() - start) * 1000.0
            self.db.upsert_stage(
                execution_id,
                stage,
                status="failed",
                finished_at=utc_now_iso(),
                duration_ms=duration_ms,
                meta_json={"error": str(e)},
            )
            self.db.add_log(
                execution_id,
                "error",
                "stage_error",
                stage_name=stage,
                agent_name=stage_spec.agent_name,
                data={"error": str(e)},
            )
            self.db.update_execution(execution_id, status="failed", finished_at=utc_now_iso(), error=str(e))
            raise

    def _export_google_docs_if_configured(self, execution_id: str, config: ExecutionConfig) -> None:
        finalize = self.db.get_stage(execution_id, "finalize")
        if not finalize or finalize.get("status") != "completed":
            return
        output_md = finalize.get("output_text") or ""
        if not output_md.strip():
            return

        title = (config.topic or "SuperCrew Output").strip()[:120]
        folder_id = os.getenv("GOOGLE_DOCS_FOLDER_ID", "").strip() or None

        client = MCPStdioToolClient()
        try:
            result = client.call_tool(
                "google_docs_create_from_markdown",
                {"title": title, "markdown": output_md, "folder_id": folder_id},
            )
            payload = result.content if isinstance(result.content, dict) else {"result": result.content}
            self.db.add_log(execution_id, "info", "google_docs_export_ok", data=payload)
            meta = finalize.get("meta") or {}
            if isinstance(meta, dict):
                meta["google_docs"] = payload
                self.db.update_stage_meta(execution_id, "finalize", meta)
        except Exception as e:
            self.db.add_log(execution_id, "error", "google_docs_export_failed", data={"error": str(e)})
