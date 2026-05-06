import time
from typing import Any

from flask import Blueprint, current_app, jsonify, render_template, request

from agents.factory import AGENTS, build_agent
from services.llm_service import LLMConfig, build_llm
from services.job_registry import job_registry
from services.prompt_service import PromptService
from tasks.factory import StageSpec
from tools.crewai_tools import mcp_fetch_url, mcp_web_search


agent_lab_bp = Blueprint("agent_lab", __name__, url_prefix="/lab")


@agent_lab_bp.get("/agents")
def agents_list():
    db = current_app.extensions["db"]
    prompt_service = PromptService(db)
    agents = []
    for agent_name in AGENTS.keys():
        latest = prompt_service.get_latest(agent_name)
        agents.append({"name": agent_name, "latest_prompt": latest})
    return render_template("agent_lab.html", agents=agents)


@agent_lab_bp.get("/agents/<agent_name>")
def agent_edit(agent_name: str):
    if agent_name not in AGENTS:
        return ("Not found", 404)
    db = current_app.extensions["db"]
    prompt_service = PromptService(db)
    versions = prompt_service.list_versions(agent_name)
    latest = prompt_service.get_latest(agent_name)
    return render_template("agent_edit.html", agent_name=agent_name, latest=latest, versions=versions)


@agent_lab_bp.post("/agents/<agent_name>/save")
def agent_save(agent_name: str):
    if agent_name not in AGENTS:
        return ("Not found", 404)
    name = (request.form.get("name") or "manual").strip() or "manual"
    prompt_text = (request.form.get("prompt_text") or "").strip()
    if not prompt_text:
        return ("Prompt vazio", 400)
    db = current_app.extensions["db"]
    prompt_service = PromptService(db)
    prompt_service.save_new_version(agent_name, name=name, prompt_text=prompt_text)
    return ("OK", 200)


@agent_lab_bp.post("/api/agents/<agent_name>/run")
def api_agent_run(agent_name: str):
    if agent_name not in AGENTS:
        return jsonify({"error": "not_found"}), 404

    payload = request.get_json(silent=True) or {}
    openrouter_api_key = (payload.get("openrouter_api_key") or "").strip()
    model = (payload.get("model") or "").strip()
    input_text = (payload.get("input_text") or "").strip()
    temperature = float(payload.get("temperature") or 0.2)

    if not openrouter_api_key:
        global_secrets = job_registry.get_secrets("__global__")
        openrouter_api_key = global_secrets.openrouter_api_key if global_secrets else ""
    if not openrouter_api_key:
        return jsonify({"error": "missing_api_key"}), 400
    if not model:
        runtime_settings = current_app.extensions["runtime_settings"]
        cfg = current_app.extensions["app_config"]
        model = runtime_settings.get("default_model") or cfg.default_model

    cfg = current_app.extensions["app_config"]
    llm = build_llm(
        LLMConfig(
            base_url=cfg.openrouter_base_url,
            api_key=openrouter_api_key,
            model=model,
            temperature=temperature,
        )
    )

    db = current_app.extensions["db"]
    prompt_service = PromptService(db)
    prompt = prompt_service.get_latest(agent_name)

    stage_spec = StageSpec(stage="lab", label="Lab", agent_name=agent_name, expected_output="Saída livre")

    logs: list[dict[str, Any]] = []

    def step_callback(step: Any) -> None:
        logs.append({"type": "step", "value": str(step)[:4000]})

    tools = []
    if agent_name == "Researcher":
        tools = [mcp_web_search, mcp_fetch_url]

    agent = build_agent(agent_name, llm=llm, prompt_text=prompt["prompt_text"], tools=tools, step_callback=step_callback)

    from crewai import Crew, Process, Task

    task = Task(
        description="\n\n".join(["LAB INPUT:", input_text, "Saída: responda com transparência e inclua estrutura quando fizer sentido."]),
        expected_output=stage_spec.expected_output,
        agent=agent,
    )
    crew = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=True)

    start = time.perf_counter()
    result = crew.kickoff()
    duration_ms = (time.perf_counter() - start) * 1000.0

    output_text = str(result)
    if hasattr(result, "raw") and isinstance(getattr(result, "raw"), str):
        output_text = getattr(result, "raw")

    return jsonify(
        {
            "agent": agent_name,
            "model": model,
            "duration_ms": duration_ms,
            "prompt_version_id": prompt["id"],
            "output_text": output_text,
            "logs": logs,
        }
    )
