from concurrent.futures import ThreadPoolExecutor
from typing import TypedDict

from langgraph.graph import StateGraph, START, END

from agents.analysis import analysis_agent
from agents.planner import planner_agent
from agents.reviewer import reviewer_agent
from agents.security import security_agent
from agents.test_generator import test_generator_agent
from test_builder import build_tests
from test_validator import run_test


class TestPilotState(TypedDict, total=False):
    __test__ = False

    code: str
    functions: dict[str, str]
    plan: str
    analysis: str
    security: str
    test_cases: list[dict]
    results: list[dict]
    review: str


def planner_node(state: TestPilotState):
    return {"plan": planner_agent(state["code"])}


def analysis_node(state: TestPilotState):
    return {"analysis": analysis_agent(state["code"])}


def security_node(state: TestPilotState):
    return {"security": security_agent(state["code"])}


def generator_node(state: TestPilotState):
    return {
        "test_cases": test_generator_agent(
            state["code"], state["functions"], state["plan"], state["analysis"]
        )
    }


def run_tests_node(state: TestPilotState):

    tests = build_tests(state["code"], state["test_cases"])

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = pool.map(lambda test: run_test(state["code"], test), tests)

        return {"results": list(results)}


def reviewer_node(state: TestPilotState):

    if not state["results"]:
        return {"review": "No usable tests were generated."}

    summary = "\n".join(
        f"{'PASSED' if r['passed'] else 'FAILED'}: {r['call']} "
        f"expected {r['expected']} {r['error']}"
        for r in state["results"]
    )

    return {"review": reviewer_agent(state["code"], summary)}


workflow = StateGraph(TestPilotState)

workflow.add_node("planner", planner_node)
workflow.add_node("analyzer", analysis_node)
workflow.add_node("security_check", security_node)
workflow.add_node("generator", generator_node)
workflow.add_node("run_tests", run_tests_node)
workflow.add_node("reviewer", reviewer_node)

workflow.add_edge(START, "planner")
workflow.add_edge(START, "analyzer")
workflow.add_edge(START, "security_check")
workflow.add_edge(["planner", "analyzer", "security_check"], "generator")
workflow.add_edge("generator", "run_tests")
workflow.add_edge("run_tests", "reviewer")
workflow.add_edge("reviewer", END)

testpilot_graph = workflow.compile()
