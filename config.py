import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class AppConfig:
    flask_secret_key: str
    storage_dir: str
    database_path: str
    openrouter_base_url: str
    default_model: str

    @staticmethod
    def from_env() -> "AppConfig":
        load_dotenv(override=False)

        storage_dir = os.getenv("STORAGE_DIR", os.path.join(os.getcwd(), "storage"))
        database_path = os.getenv("DATABASE_PATH", os.path.join(storage_dir, "app.db"))

        return AppConfig(
            flask_secret_key=os.getenv("FLASK_SECRET_KEY", "change-me"),
            storage_dir=storage_dir,
            database_path=database_path,
            openrouter_base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
            default_model=os.getenv("DEFAULT_MODEL", "openai/gpt-4o-mini"),
        )
