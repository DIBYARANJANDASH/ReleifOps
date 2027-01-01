"""Intake graph. It ends with a draft or a failure; a person takes it from there."""

from typing import NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents.report_intelligence import ExtractionFailed, extract
from app.providers.llm import LLM
from app.schemas.intelligence import IncidentDraft, ReportIntelligenceInput


class IntakeState(TypedDict):
    input: ReportIntelligenceInput
    draft: NotRequired[IncidentDraft]
    error: NotRequired[str]


def run_intake(data: ReportIntelligenceInput, llm: LLM, attempts: int) -> IntakeState:
    def intelligence(state: IntakeState) -> dict[str, object]:
        try:
            return {"draft": extract(state["input"], llm, attempts)}
        except ExtractionFailed as error:
            return {"error": error.reason}

    graph = StateGraph(IntakeState)
    graph.add_node("report_intelligence", intelligence)
    graph.add_edge(START, "report_intelligence")
    graph.add_edge("report_intelligence", END)
    result: IntakeState = graph.compile().invoke({"input": data})  # type: ignore[assignment]
    return result
