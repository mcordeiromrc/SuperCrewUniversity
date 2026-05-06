import json

from flask import Blueprint, current_app, jsonify, redirect, render_template, request, url_for

from agents.factory import AGENTS
from services.execution_service import ExecutionService
from services.markdown_service import render_markdown
from tasks.factory import STAGES


executions_bp = Blueprint("executions", __name__, url_prefix="/executions")


def _execution_service() -> ExecutionService:
    db = current_app.extensions["db"]
    cfg = current_app.extensions["app_config"]
    return ExecutionService(db, openrouter_base_url=cfg.openrouter_base_url)


def _parse_overrides(form: dict) -> dict[str, str]:
    overrides: dict[str, str] = {}
    for agent_name in AGENTS.keys():
        key = f"model_override__{agent_name}"
        val = (form.get(key) or "").strip()
        if val:
            overrides[agent_name] = val
    return overrides


@executions_bp.get("/")
def list_executions():
    db = current_app.extensions["db"]
    executions = db.list_executions(limit=100)
    return render_template("executions_list.html", executions=executions)


@executions_bp.get("/compare")
def compare_executions():
    db = current_app.extensions["db"]
    executions = db.list_executions(limit=200)
    left_id = (request.args.get("left") or "").strip()
    right_id = (request.args.get("right") or "").strip()
    left = db.get_execution(left_id) if left_id else None
    right = db.get_execution(right_id) if right_id else None
    left_stages = {s["stage_name"]: s for s in (db.list_stages(left_id) if left else [])}
    right_stages = {s["stage_name"]: s for s in (db.list_stages(right_id) if right else [])}
    return render_template(
        "compare.html",
        executions=executions,
        left=left,
        right=right,
        left_stages=left_stages,
        right_stages=right_stages,
        stage_specs=STAGES,
    )


@executions_bp.get("/new")
def new_execution():
    return redirect(url_for("chat.chat_root"))


@executions_bp.post("/new")
def create_execution():
    return redirect(url_for("chat.chat_root"))


@executions_bp.get("/<execution_id>")
def view_execution(execution_id: str):
    db = current_app.extensions["db"]
    execution = db.get_execution(execution_id)
    if not execution:
        return ("Not found", 404)
    stages = db.list_stages(execution_id)
    return render_template(
        "execution_view.html",
        execution=execution,
        stages=stages,
        stage_specs=STAGES,
        agents=list(AGENTS.keys()),
    )


@executions_bp.get("/<execution_id>/result")
def view_result(execution_id: str):
    db = current_app.extensions["db"]
    execution = db.get_execution(execution_id)
    if not execution:
        return ("Not found", 404)
    stage = db.get_stage(execution_id, "finalize") or {}
    md = stage.get("output_text") or ""
    html = render_markdown(md)
    return render_template("result.html", execution=execution, md=md, html=html)


@executions_bp.get("/api/<execution_id>/status")
def api_status(execution_id: str):
    db = current_app.extensions["db"]
    execution = db.get_execution(execution_id)
    if not execution:
        return jsonify({"error": "not_found"}), 404
    stages = db.list_stages(execution_id)
    current = next((s for s in stages if s["status"] == "running"), None)
    return jsonify(
        {
            "execution": {
                "id": execution["id"],
                "status": execution["status"],
                "created_at": execution["created_at"],
                "started_at": execution["started_at"],
                "finished_at": execution["finished_at"],
                "error": execution["error"],
                "openrouter_key_last4": execution["openrouter_key_last4"],
            },
            "current_stage": current["stage_name"] if current else None,
            "stages": [
                {
                    "stage_name": s["stage_name"],
                    "status": s["status"],
                    "started_at": s["started_at"],
                    "finished_at": s["finished_at"],
                    "duration_ms": s["duration_ms"],
                    "model_used": s["model_used"],
                }
                for s in stages
            ],
        }
    )


@executions_bp.get("/api/<execution_id>/logs")
def api_logs(execution_id: str):
    db = current_app.extensions["db"]
    since_id = int(request.args.get("since_id", "0"))
    logs = db.list_logs(execution_id, since_id=since_id, limit=500)
    return jsonify({"logs": logs, "next_since_id": logs[-1]["id"] if logs else since_id})


@executions_bp.get("/api/<execution_id>/stage/<stage_name>")
def api_stage(execution_id: str, stage_name: str):
    db = current_app.extensions["db"]
    stage = db.get_stage(execution_id, stage_name)
    if not stage:
        return jsonify({"error": "not_found"}), 404
    return jsonify({"stage": stage})


@executions_bp.post("/api/<execution_id>/secrets")
def api_set_secrets(execution_id: str):
    payload = request.get_json(silent=True) or {}
    api_key = (payload.get("openrouter_api_key") or "").strip()
    if not api_key:
        return jsonify({"error": "missing_api_key"}), 400
    svc = _execution_service()
    svc.update_secrets(execution_id, openrouter_api_key=api_key)
    return jsonify({"ok": True})


@executions_bp.post("/api/<execution_id>/run")
def api_run(execution_id: str):
    payload = request.get_json(silent=True) or {}
    mode = (payload.get("mode") or "full").strip()
    stage = (payload.get("stage") or "research").strip()
    openrouter_api_key = (payload.get("openrouter_api_key") or "").strip()

    svc = _execution_service()
    if openrouter_api_key:
        svc.update_secrets(execution_id, openrouter_api_key=openrouter_api_key)

    if mode == "full":
        svc.run_async(execution_id, start_stage="research", until_stage="finalize")
        return jsonify({"ok": True})
    if mode == "single":
        svc.reset_stage(execution_id, stage)
        svc.run_async(execution_id, start_stage=stage, until_stage=stage)
        return jsonify({"ok": True})
    if mode == "from":
        svc.reset_from_stage(execution_id, stage)
        svc.run_async(execution_id, start_stage=stage, until_stage="finalize")
        return jsonify({"ok": True})
    return jsonify({"error": "invalid_mode"}), 400


@executions_bp.post("/api/<execution_id>/config")
def api_update_config(execution_id: str):
    db = current_app.extensions["db"]
    payload = request.get_json(silent=True) or {}
    execution = db.get_execution(execution_id)
    if not execution:
        return jsonify({"error": "not_found"}), 404

    cfg_obj = execution.get("config") or {}
    if "default_model" in payload and isinstance(payload["default_model"], str):
        cfg_obj["default_model"] = payload["default_model"].strip()
    if "model_overrides" in payload and isinstance(payload["model_overrides"], dict):
        cfg_obj["model_overrides"] = {k: str(v) for k, v in payload["model_overrides"].items() if str(v).strip()}
    if "topic" in payload:
        cfg_obj["topic"] = (payload.get("topic") or "").strip() or None
    if "source_url" in payload:
        cfg_obj["source_url"] = (payload.get("source_url") or "").strip() or None

    db.update_execution(execution_id, config_json=json.dumps(cfg_obj, ensure_ascii=False))
    return jsonify({"ok": True, "config": cfg_obj})
