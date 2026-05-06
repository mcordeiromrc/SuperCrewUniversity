from models.database import Database


class PromptService:
    def __init__(self, db: Database):
        self.db = db

    def get_latest(self, agent_name: str) -> dict:
        prompt = self.db.get_latest_prompt(agent_name)
        if not prompt:
            raise RuntimeError(f"Prompt não encontrado para agente: {agent_name}")
        return prompt

    def list_versions(self, agent_name: str) -> list[dict]:
        return self.db.list_prompt_versions(agent_name)

    def save_new_version(self, agent_name: str, name: str, prompt_text: str) -> dict:
        return self.db.save_prompt_version(agent_name, name=name, prompt_text=prompt_text)
