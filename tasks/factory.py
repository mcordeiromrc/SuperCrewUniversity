from dataclasses import dataclass

from crewai import Task


@dataclass(frozen=True)
class StageSpec:
    stage: str
    label: str
    agent_name: str
    expected_output: str


STAGES: list[StageSpec] = [
    StageSpec(
        stage="research",
        label="Research",
        agent_name="Researcher",
        expected_output="JSON com sources, raw_notes, assumptions",
    ),
    StageSpec(
        stage="curate",
        label="Curate",
        agent_name="Curator",
        expected_output="JSON com curated_sources, key_points, discarded",
    ),
    StageSpec(
        stage="structure",
        label="Structure",
        agent_name="Instructional Designer",
        expected_output="JSON com outline, learning_objectives, flow",
    ),
    StageSpec(
        stage="write",
        label="Write",
        agent_name="Writer",
        expected_output="Markdown do conteúdo completo",
    ),
    StageSpec(
        stage="enhance",
        label="Enhance",
        agent_name="Enhancer",
        expected_output="Markdown melhorado",
    ),
    StageSpec(
        stage="review",
        label="Review",
        agent_name="Reviewer",
        expected_output="JSON com issues, suggestions, confidence",
    ),
    StageSpec(
        stage="finalize",
        label="Finalize",
        agent_name="Finalizer",
        expected_output="Markdown final com seção Fontes",
    ),
]


def stage_by_name(stage: str) -> StageSpec:
    for s in STAGES:
        if s.stage == stage:
            return s
    raise KeyError(stage)


def build_task(stage: StageSpec, *, agent, input_text: str, topic: str | None, source_url: str | None) -> Task:
    header_parts = []
    if topic:
        header_parts.append(f"TEMA: {topic}")
    if source_url:
        header_parts.append(f"LINK: {source_url}")
    header = "\n".join(header_parts) if header_parts else ""

    description = "\n\n".join(
        part
        for part in [
            header,
            f"ETAPA: {stage.label}",
            "INPUT:",
            input_text or "",
            "REQUISITOS:",
            stage.expected_output,
        ]
        if part != ""
    )

    return Task(
        description=description,
        expected_output=stage.expected_output,
        agent=agent,
    )

