from flask import Blueprint, current_app, jsonify, render_template, request

from agents.factory import AGENTS
from services.job_registry import JobSecrets, job_registry


settings_bp = Blueprint("settings", __name__, url_prefix="/settings")


@settings_bp.get("")
def settings_page():
    runtime_settings = current_app.extensions["runtime_settings"]
    global_secrets = job_registry.get_secrets("__global__")
    last4 = global_secrets.openrouter_api_key[-4:] if global_secrets and global_secrets.openrouter_api_key else None
    agent_models = runtime_settings.get("agent_models") or {}
    agent_keys_last4: dict[str, str | None] = {}
    for agent_name in AGENTS.keys():
        s = job_registry.get_agent_secrets(agent_name)
        agent_keys_last4[agent_name] = s.openrouter_api_key[-4:] if s and s.openrouter_api_key else None
    return render_template(
        "settings.html",
        default_model=runtime_settings.get("default_model") or current_app.extensions["app_config"].default_model,
        openrouter_key_last4=last4,
        agents=list(AGENTS.keys()),
        agent_models=agent_models,
        agent_keys_last4=agent_keys_last4,
    )


@settings_bp.post("/api")
def settings_api():
    payload = request.get_json(silent=True) or {}
    api_key = (payload.get("openrouter_api_key") or "").strip()
    default_model = (payload.get("default_model") or "").strip()
    agent_models = payload.get("agent_models") if isinstance(payload.get("agent_models"), dict) else None
    agent_keys = payload.get("agent_keys") if isinstance(payload.get("agent_keys"), dict) else None

    runtime_settings = current_app.extensions["runtime_settings"]
    if default_model:
        runtime_settings["default_model"] = default_model
    if agent_models is not None:
        runtime_settings["agent_models"] = {k: str(v).strip() for k, v in agent_models.items() if str(v).strip()}

    if api_key:
        job_registry.set_secrets("__global__", JobSecrets(openrouter_api_key=api_key))
    if agent_keys is not None:
        for agent_name, key in agent_keys.items():
            if agent_name not in AGENTS:
                continue
            key = str(key).strip()
            if not key:
                job_registry.clear_agent_secrets(agent_name)
            else:
                job_registry.set_agent_secrets(agent_name, JobSecrets(openrouter_api_key=key))

    global_secrets = job_registry.get_secrets("__global__")
    last4 = global_secrets.openrouter_api_key[-4:] if global_secrets and global_secrets.openrouter_api_key else None
    agent_keys_last4: dict[str, str | None] = {}
    for agent_name in AGENTS.keys():
        s = job_registry.get_agent_secrets(agent_name)
        agent_keys_last4[agent_name] = s.openrouter_api_key[-4:] if s and s.openrouter_api_key else None
    return jsonify(
        {
            "ok": True,
            "default_model": runtime_settings.get("default_model"),
            "openrouter_key_last4": last4,
            "agent_models": runtime_settings.get("agent_models") or {},
            "agent_keys_last4": agent_keys_last4,
        }
    )
