from flask import Blueprint, current_app, redirect, render_template, url_for


home_bp = Blueprint("home", __name__)


@home_bp.get("/")
def root():
    return redirect(url_for("chat.chat_root"))


@home_bp.get("/dashboard")
def dashboard():
    db = current_app.extensions["db"]
    executions = db.list_executions(limit=10)
    stats = {
        "total": len(db.list_executions(limit=1000)),
        "recent": len(executions),
        "running": sum(1 for e in executions if e["status"] == "running"),
        "failed": sum(1 for e in executions if e["status"] == "failed"),
    }
    return render_template("dashboard.html", executions=executions, stats=stats)
