import json
import re

from flask import Blueprint, current_app, jsonify, redirect, render_template, request, url_for

from services.execution_service import ExecutionService
from tasks.factory import STAGES


chat_bp = Blueprint("chat", __name__, url_prefix="/chat")


URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)


def _execution_service() -> ExecutionService:
    db = current_app.extensions["db"]
    cfg = current_app.extensions["app_config"]
    return ExecutionService(db, openrouter_base_url=cfg.openrouter_base_url)


def _extract_url(message: str) -> str | None:
    m = URL_RE.search(message or "")
    return m.group(0) if m else None


def _strip_urls(message: str) -> str:
    return URL_RE.sub("", message or "").strip()


def _get_or_create_default_chat_id() -> int:
    db = current_app.extensions["db"]
    chats = db.list_chats(limit=1)
    if chats:
        return int(chats[0]["id"])
    created = db.create_chat("Chat 1")
    return int(created["id"])


@chat_bp.get("")
def chat_root():
    return redirect(url_for("chat.chat_page", chat_id=_get_or_create_default_chat_id()))


@chat_bp.get("/<int:chat_id>")
def chat_page(chat_id: int):
    db = current_app.extensions["db"]
    chats = db.list_chats(limit=50)
    if not any(int(c["id"]) == int(chat_id) for c in chats):
        return redirect(url_for("chat.chat_page", chat_id=_get_or_create_default_chat_id()))

    messages = db.list_chat_messages(since_id=0, limit=200, chat_id=chat_id)
    runtime_settings = current_app.extensions["runtime_settings"]
    cfg = current_app.extensions["app_config"]
    return render_template(
        "chat.html",
        messages=messages,
        default_model=runtime_settings.get("default_model") or cfg.default_model,
        stage_specs=[{"stage": s.stage, "label": s.label, "agent_name": s.agent_name} for s in STAGES],
        chats=chats,
        chat_id=chat_id,
    )


@chat_bp.get("/api/messages")
def api_messages():
    db = current_app.extensions["db"]
    chat_id = int(request.args.get("chat_id", "0")) or _get_or_create_default_chat_id()
    since_id = int(request.args.get("since_id", "0"))
    messages = db.list_chat_messages(since_id=since_id, limit=200, chat_id=chat_id)
    next_since_id = messages[-1]["id"] if messages else since_id
    return jsonify({"messages": messages, "next_since_id": next_since_id})


@chat_bp.post("/api/send")
def api_send():
    db = current_app.extensions["db"]
    payload = request.get_json(silent=True) or {}
    chat_id = int(payload.get("chat_id") or 0) or _get_or_create_default_chat_id()
    message = (payload.get("message") or "").strip()
    if not message:
        return jsonify({"error": "empty_message"}), 400

    url = _extract_url(message)
    topic = _strip_urls(message) or None

    user_msg = db.add_chat_message_to_chat(chat_id=chat_id, role="user", content=message, execution_id=None)
    assistant_msg = db.add_chat_message_to_chat(chat_id=chat_id, role="assistant", content="Processando…", execution_id=None)

    runtime_settings = current_app.extensions["runtime_settings"]
    cfg = current_app.extensions["app_config"]
    default_model = runtime_settings.get("default_model") or cfg.default_model
    agent_models = runtime_settings.get("agent_models") or {}

    svc = _execution_service()
    execution_id = svc.create_execution(
        topic=topic,
        source_url=url,
        default_model=default_model,
        model_overrides=agent_models,
        openrouter_api_key="",
        run_now=True,
    )

    assistant_msg = {"id": assistant_msg["id"], "created_at": assistant_msg["created_at"], "role": "assistant", "content": "Processando…", "execution_id": execution_id}
    with db.connect() as conn:
        conn.execute("UPDATE chat_messages SET execution_id = ? WHERE id = ?", (execution_id, assistant_msg["id"]))
        conn.execute("UPDATE chat_messages SET execution_id = ? WHERE id = ?", (execution_id, user_msg["id"]))

    exec_row = db.get_execution(execution_id) or {}
    cfg_obj = exec_row.get("config") or {}
    cfg_obj["chat"] = {"user_msg_id": user_msg["id"], "assistant_msg_id": assistant_msg["id"], "user_message": message}
    db.update_execution(execution_id, config_json=json.dumps(cfg_obj, ensure_ascii=False))

    return jsonify(
        {
            "ok": True,
            "execution_id": execution_id,
            "user_msg": user_msg,
            "assistant_msg": assistant_msg,
        }
    )


@chat_bp.post("/api/chats")
def api_create_chat():
    db = current_app.extensions["db"]
    payload = request.get_json(silent=True) or {}
    title = (payload.get("title") or "").strip() or None
    chat = db.create_chat(title=title)
    return jsonify({"ok": True, "chat": chat})


@chat_bp.delete("/api/chats/<int:chat_id>")
def api_delete_chat(chat_id: int):
    db = current_app.extensions["db"]
    db.delete_chat(chat_id)
    return jsonify({"ok": True})
