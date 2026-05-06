import os

from flask import Flask

from config import AppConfig
from models.database import Database
from routes.agent_lab import agent_lab_bp
from routes.chat import chat_bp
from routes.executions import executions_bp
from routes.home import home_bp
from routes.settings import settings_bp


def create_app() -> Flask:
    config = AppConfig.from_env()

    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=config.flask_secret_key,
        TEMPLATES_AUTO_RELOAD=True,
    )

    os.makedirs(config.storage_dir, exist_ok=True)
    db = Database(config.database_path)
    db.ensure_schema()
    app.extensions["db"] = db
    app.extensions["app_config"] = config
    app.extensions["runtime_settings"] = {"default_model": config.default_model, "agent_models": {}}

    app.register_blueprint(home_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(executions_bp)
    app.register_blueprint(agent_lab_bp)
    app.register_blueprint(settings_bp)

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
