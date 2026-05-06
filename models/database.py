import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Generator


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, path: str):
        self.path = path

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection, None, None]:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        conn = sqlite3.connect(self.path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def ensure_schema(self) -> None:
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    title TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS executions (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT,
                    status TEXT NOT NULL,
                    topic TEXT,
                    source_url TEXT,
                    model_default TEXT,
                    config_json TEXT NOT NULL,
                    openrouter_key_last4 TEXT,
                    error TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    execution_id TEXT,
                    chat_id INTEGER
                )
                """
            )
            cols = conn.execute("PRAGMA table_info(chat_messages)").fetchall()
            col_names = {c["name"] for c in cols}
            if "chat_id" not in col_names:
                conn.execute("ALTER TABLE chat_messages ADD COLUMN chat_id INTEGER;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS stages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    execution_id TEXT NOT NULL,
                    stage_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT,
                    input_text TEXT,
                    output_text TEXT,
                    model_used TEXT,
                    prompt_version_id INTEGER,
                    meta_json TEXT NOT NULL,
                    duration_ms REAL,
                    tokens_prompt INTEGER,
                    tokens_completion INTEGER,
                    tokens_total INTEGER,
                    cost_usd REAL,
                    UNIQUE(execution_id, stage_name)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    execution_id TEXT NOT NULL,
                    stage_name TEXT,
                    agent_name TEXT,
                    level TEXT NOT NULL,
                    ts TEXT NOT NULL,
                    message TEXT NOT NULL,
                    data_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS prompts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    agent_name TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    prompt_text TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(agent_name, version)
                )
                """
            )

            row = conn.execute("SELECT COUNT(*) AS c FROM prompts").fetchone()
            if int(row["c"]) == 0:
                self._seed_default_prompts(conn)

            default_chat_id = self._ensure_default_chat(conn)
            conn.execute("UPDATE chat_messages SET chat_id = ? WHERE chat_id IS NULL", (default_chat_id,))

    def _ensure_default_chat(self, conn: sqlite3.Connection) -> int:
        row = conn.execute("SELECT id FROM chats ORDER BY id ASC LIMIT 1").fetchone()
        if row:
            return int(row["id"])
        now = utc_now_iso()
        cur = conn.execute("INSERT INTO chats (created_at, title) VALUES (?, ?)", (now, "Chat 1"))
        if cur.lastrowid is None:
            raise RuntimeError("Falha ao criar chat padrão (lastrowid None)")
        return int(cur.lastrowid)

    def _seed_default_prompts(self, conn: sqlite3.Connection) -> None:
        defaults: dict[str, str] = {
            "Researcher": (
                "Você é um pesquisador técnico. Use ferramentas quando necessário para buscar informações e fontes. "
                "Retorne um JSON com: sources (lista com title,url,notes), raw_notes (texto), assumptions (lista)."
            ),
            "Curator": (
                "Você é um curador crítico. Avalie as fontes e notas, remova o que for fraco, redundante ou duvidoso. "
                "Retorne JSON com: curated_sources, key_points, discarded (com motivo)."
            ),
            "Instructional Designer": (
                "Você é um designer instrucional. Transforme os pontos-chave em uma estrutura didática com índice, "
                "objetivos de aprendizagem e sequência lógica. Retorne JSON com: outline, learning_objectives, flow."
            ),
            "Writer": (
                "Você é um redator educacional. Escreva o conteúdo completo em Markdown com seções claras, "
                "explicações passo a passo e exemplos quando adequado."
            ),
            "Enhancer": (
                "Você é um aprimorador. Melhore o texto adicionando exemplos, analogias, explicações extras e "
                "checagens de clareza. Preserve Markdown."
            ),
            "Reviewer": (
                "Você é um revisor crítico. Avalie qualidade, lacunas, inconsistências e riscos de alucinação. "
                "Retorne JSON com: issues (lista), suggestions, confidence (0-1)."
            ),
            "Finalizer": (
                "Você é o finalizador. Aplique as sugestões do revisor e organize o conteúdo final em Markdown. "
                "Inclua uma seção 'Fontes' com links das fontes curadas."
            ),
        }
        now = utc_now_iso()
        for agent_name, prompt_text in defaults.items():
            conn.execute(
                """
                INSERT INTO prompts (agent_name, version, name, prompt_text, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (agent_name, 1, "default", prompt_text, now),
            )

    def insert_execution(self, execution: dict[str, Any]) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO executions (
                    id, created_at, started_at, finished_at, status, topic, source_url,
                    model_default, config_json, openrouter_key_last4, error
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    execution["id"],
                    execution["created_at"],
                    execution.get("started_at"),
                    execution.get("finished_at"),
                    execution["status"],
                    execution.get("topic"),
                    execution.get("source_url"),
                    execution.get("model_default"),
                    json.dumps(execution.get("config", {}), ensure_ascii=False),
                    execution.get("openrouter_key_last4"),
                    execution.get("error"),
                ),
            )

    def update_execution(self, execution_id: str, **fields: Any) -> None:
        if not fields:
            return
        allowed = {
            "started_at",
            "finished_at",
            "status",
            "topic",
            "source_url",
            "model_default",
            "config_json",
            "openrouter_key_last4",
            "error",
        }
        for key in list(fields.keys()):
            if key not in allowed:
                del fields[key]
        if not fields:
            return
        assignments = ", ".join([f"{k} = ?" for k in fields.keys()])
        values = list(fields.values())
        values.append(execution_id)
        with self.connect() as conn:
            conn.execute(f"UPDATE executions SET {assignments} WHERE id = ?", values)

    def get_execution(self, execution_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM executions WHERE id = ?", (execution_id,)).fetchone()
            if not row:
                return None
            data = dict(row)
            data["config"] = json.loads(data["config_json"] or "{}")
            return data

    def list_executions(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM executions ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            out: list[dict[str, Any]] = []
            for row in rows:
                d = dict(row)
                d["config"] = json.loads(d["config_json"] or "{}")
                out.append(d)
            return out

    def upsert_stage(self, execution_id: str, stage_name: str, **fields: Any) -> None:
        meta_json = fields.pop("meta_json", None)
        if meta_json is None:
            meta_json = {}
        if isinstance(meta_json, str):
            meta_json_str = meta_json
        else:
            meta_json_str = json.dumps(meta_json, ensure_ascii=False)

        base = {
            "status": fields.get("status", "pending"),
            "started_at": fields.get("started_at"),
            "finished_at": fields.get("finished_at"),
            "input_text": fields.get("input_text"),
            "output_text": fields.get("output_text"),
            "model_used": fields.get("model_used"),
            "prompt_version_id": fields.get("prompt_version_id"),
            "meta_json": meta_json_str,
            "duration_ms": fields.get("duration_ms"),
            "tokens_prompt": fields.get("tokens_prompt"),
            "tokens_completion": fields.get("tokens_completion"),
            "tokens_total": fields.get("tokens_total"),
            "cost_usd": fields.get("cost_usd"),
        }
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO stages (
                    execution_id, stage_name, status, started_at, finished_at, input_text, output_text,
                    model_used, prompt_version_id, meta_json, duration_ms, tokens_prompt,
                    tokens_completion, tokens_total, cost_usd
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(execution_id, stage_name) DO UPDATE SET
                    status=excluded.status,
                    started_at=excluded.started_at,
                    finished_at=excluded.finished_at,
                    input_text=excluded.input_text,
                    output_text=excluded.output_text,
                    model_used=excluded.model_used,
                    prompt_version_id=excluded.prompt_version_id,
                    meta_json=excluded.meta_json,
                    duration_ms=excluded.duration_ms,
                    tokens_prompt=excluded.tokens_prompt,
                    tokens_completion=excluded.tokens_completion,
                    tokens_total=excluded.tokens_total,
                    cost_usd=excluded.cost_usd
                """,
                (
                    execution_id,
                    stage_name,
                    base["status"],
                    base["started_at"],
                    base["finished_at"],
                    base["input_text"],
                    base["output_text"],
                    base["model_used"],
                    base["prompt_version_id"],
                    base["meta_json"],
                    base["duration_ms"],
                    base["tokens_prompt"],
                    base["tokens_completion"],
                    base["tokens_total"],
                    base["cost_usd"],
                ),
            )

    def list_stages(self, execution_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM stages WHERE execution_id = ? ORDER BY id ASC",
                (execution_id,),
            ).fetchall()
            out: list[dict[str, Any]] = []
            for row in rows:
                d = dict(row)
                d["meta"] = json.loads(d["meta_json"] or "{}")
                out.append(d)
            return out

    def get_stage(self, execution_id: str, stage_name: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM stages WHERE execution_id = ? AND stage_name = ?",
                (execution_id, stage_name),
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            d["meta"] = json.loads(d["meta_json"] or "{}")
            return d

    def update_stage_meta(self, execution_id: str, stage_name: str, meta: dict[str, Any]) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE stages SET meta_json = ? WHERE execution_id = ? AND stage_name = ?",
                (json.dumps(meta, ensure_ascii=False), execution_id, stage_name),
            )

    def add_log(
        self,
        execution_id: str,
        level: str,
        message: str,
        stage_name: str | None = None,
        agent_name: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> int:
        if data is None:
            data = {}
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO logs (execution_id, stage_name, agent_name, level, ts, message, data_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    execution_id,
                    stage_name,
                    agent_name,
                    level,
                    utc_now_iso(),
                    message,
                    json.dumps(data, ensure_ascii=False),
                ),
            )
            if cur.lastrowid is None:
                raise RuntimeError("Falha ao inserir log (lastrowid None)")
            return int(cur.lastrowid)

    def list_logs(self, execution_id: str, since_id: int = 0, limit: int = 500) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM logs
                WHERE execution_id = ? AND id > ?
                ORDER BY id ASC
                LIMIT ?
                """,
                (execution_id, since_id, limit),
            ).fetchall()
            out: list[dict[str, Any]] = []
            for row in rows:
                d = dict(row)
                d["data"] = json.loads(d["data_json"] or "{}")
                out.append(d)
            return out

    def list_prompt_versions(self, agent_name: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM prompts WHERE agent_name = ? ORDER BY version DESC",
                (agent_name,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_latest_prompt(self, agent_name: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM prompts WHERE agent_name = ? ORDER BY version DESC LIMIT 1",
                (agent_name,),
            ).fetchone()
            return dict(row) if row else None

    def save_prompt_version(self, agent_name: str, name: str, prompt_text: str) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT COALESCE(MAX(version), 0) AS v FROM prompts WHERE agent_name = ?",
                (agent_name,),
            ).fetchone()
            next_version = int(row["v"]) + 1
            now = utc_now_iso()
            cur = conn.execute(
                """
                INSERT INTO prompts (agent_name, version, name, prompt_text, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (agent_name, next_version, name, prompt_text, now),
            )
            if cur.lastrowid is None:
                raise RuntimeError("Falha ao inserir prompt (lastrowid None)")
            return {
                "id": int(cur.lastrowid),
                "agent_name": agent_name,
                "version": next_version,
                "name": name,
                "prompt_text": prompt_text,
                "created_at": now,
            }

    def add_chat_message(self, role: str, content: str, execution_id: str | None = None) -> dict[str, Any]:
        with self.connect() as conn:
            now = utc_now_iso()
            cur = conn.execute(
                """
                INSERT INTO chat_messages (created_at, role, content, execution_id, chat_id)
                VALUES (?, ?, ?, ?, ?)
                """,
                (now, role, content, execution_id, self._ensure_default_chat(conn)),
            )
            if cur.lastrowid is None:
                raise RuntimeError("Falha ao inserir chat_message (lastrowid None)")
            return {"id": int(cur.lastrowid), "created_at": now, "role": role, "content": content, "execution_id": execution_id}

    def add_chat_message_to_chat(self, chat_id: int, role: str, content: str, execution_id: str | None = None) -> dict[str, Any]:
        with self.connect() as conn:
            now = utc_now_iso()
            cur = conn.execute(
                """
                INSERT INTO chat_messages (created_at, role, content, execution_id, chat_id)
                VALUES (?, ?, ?, ?, ?)
                """,
                (now, role, content, execution_id, chat_id),
            )
            if cur.lastrowid is None:
                raise RuntimeError("Falha ao inserir chat_message (lastrowid None)")
            return {"id": int(cur.lastrowid), "created_at": now, "role": role, "content": content, "execution_id": execution_id, "chat_id": chat_id}

    def update_chat_message(self, message_id: int, content: str) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE chat_messages SET content = ? WHERE id = ?", (content, message_id))

    def list_chat_messages(self, since_id: int = 0, limit: int = 200, chat_id: int | None = None) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if chat_id is None:
                chat_id = self._ensure_default_chat(conn)
            rows = conn.execute(
                """
                SELECT * FROM chat_messages
                WHERE id > ? AND chat_id = ?
                ORDER BY id ASC
                LIMIT ?
                """,
                (since_id, chat_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_chats(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM chats ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]

    def create_chat(self, title: str | None = None) -> dict[str, Any]:
        with self.connect() as conn:
            now = utc_now_iso()
            if not title:
                row = conn.execute("SELECT COALESCE(MAX(id), 0) AS m FROM chats").fetchone()
                n = int(row["m"]) + 1
                title = f"Chat {n}"
            cur = conn.execute("INSERT INTO chats (created_at, title) VALUES (?, ?)", (now, title))
            if cur.lastrowid is None:
                raise RuntimeError("Falha ao criar chat (lastrowid None)")
            chat_id = int(cur.lastrowid)
            return {"id": chat_id, "created_at": now, "title": title}

    def delete_chat(self, chat_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM chat_messages WHERE chat_id = ?", (chat_id,))
            conn.execute("DELETE FROM chats WHERE id = ?", (chat_id,))
