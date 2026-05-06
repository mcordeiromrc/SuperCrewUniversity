from dataclasses import dataclass
from typing import Callable

from crewai import Agent


@dataclass(frozen=True)
class AgentSpec:
    name: str
    role: str
    goal: str
    backstory: str


AGENTS: dict[str, AgentSpec] = {
    "Researcher": AgentSpec(
        name="Researcher",
        role="Research Specialist",
        goal="Buscar informações e fontes confiáveis para o tema solicitado",
        backstory="Você é um pesquisador experiente e metódico, focado em fontes primárias e qualidade.",
    ),
    "Curator": AgentSpec(
        name="Curator",
        role="Source Curator",
        goal="Filtrar e avaliar fontes, priorizando qualidade e removendo conteúdo ruim",
        backstory="Você é um curador crítico que prefere rigor, sinaliza incertezas e elimina ruído.",
    ),
    "Instructional Designer": AgentSpec(
        name="Instructional Designer",
        role="Instructional Designer",
        goal="Estruturar o conteúdo de forma didática e sequencial",
        backstory="Você projeta aulas e trilhas com objetivos claros e progressão lógica.",
    ),
    "Writer": AgentSpec(
        name="Writer",
        role="Educational Writer",
        goal="Gerar o conteúdo educacional completo com linguagem clara e explicativa",
        backstory="Você escreve material didático objetivo, com exemplos e boa organização.",
    ),
    "Enhancer": AgentSpec(
        name="Enhancer",
        role="Content Enhancer",
        goal="Adicionar exemplos, analogias e explicações extras para aumentar clareza",
        backstory="Você melhora textos para maximizar compreensão, mantendo consistência.",
    ),
    "Reviewer": AgentSpec(
        name="Reviewer",
        role="Quality Reviewer",
        goal="Avaliar a qualidade final e identificar problemas e lacunas",
        backstory="Você revisa criticamente: clareza, precisão, completude e riscos de alucinação.",
    ),
    "Finalizer": AgentSpec(
        name="Finalizer",
        role="Final Content Organizer",
        goal="Organizar o conteúdo final estruturado para publicação interna do laboratório",
        backstory="Você consolida saídas, aplica correções e entrega um resultado final coeso.",
    ),
}


def build_agent(
    agent_name: str,
    *,
    llm,
    prompt_text: str,
    tools: list | None = None,
    step_callback: Callable | None = None,
) -> Agent:
    spec = AGENTS[agent_name]
    return Agent(
        role=spec.role,
        goal=spec.goal,
        backstory=spec.backstory,
        llm=llm,
        tools=tools or [],
        verbose=True,
        allow_delegation=False,
        system_template=prompt_text,
        step_callback=step_callback,
    )

