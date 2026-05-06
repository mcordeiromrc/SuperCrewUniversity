from dataclasses import dataclass

from crewai import LLM


@dataclass(frozen=True)
class LLMConfig:
    base_url: str
    api_key: str
    model: str
    temperature: float = 0.2
    timeout: int = 120
    max_tokens: int | None = None


def build_llm(config: LLMConfig) -> LLM:
    kwargs: dict = {
        "model": config.model,
        "api_key": config.api_key,
        "base_url": config.base_url,
        "temperature": config.temperature,
        "timeout": config.timeout,
    }
    if config.max_tokens is not None:
        kwargs["max_tokens"] = config.max_tokens
    return LLM(**kwargs)
