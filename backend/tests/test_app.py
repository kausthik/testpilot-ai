import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent))

from agents import test_generator
from graph import workflow
from main import app
from test_builder import build_tests
from test_validator import run_test


client = TestClient(app, base_url="http://localhost")


def case(input, expected, function="f", name="t"):
    return {"name": name, "function": function, "input": input,
            "expected": expected, "reason": ""}


def run(code, *cases):
    tests = build_tests(code, list(cases))
    return [run_test(code, test) for test in tests]


@pytest.mark.parametrize("code, input, expected", [
    ("def f(x): return x * x", "3", "9"),
    ("def f(): return None", "", "None"),
    ("def f(xs): return sum(xs)", "[1, 2, 3]", "6"),
    ("def f(a, b): return a / b", "1, 0", "ZeroDivisionError"),
    ("def f(a, b): return a / b", "1, 0", "ZeroDivisionError: division by zero"),
    ("def f(a, sep='-'): return a + sep", "'a', sep='+'", "'a+'"),
    ("from __future__ import annotations\ndef f(x: int): return x", "1", "1"),
])
def test_correct_cases_pass(code, input, expected):
    assert [r["passed"] for r in run(code, case(input, expected))] == [True]


def test_wrong_expectation_is_reported_not_hidden():
    [result] = run("def f(x): return x + 1", case("1", "3"))
    assert not result["passed"]
    assert "assert 2 == 3" in result["error"]


def test_exit_does_not_count_as_passed():
    [result] = run("import os\ndef f(): os._exit(0)", case("", "None"))
    assert not result["passed"]


def test_unusable_and_injected_cases_are_skipped():
    assert build_tests("def f(x): return x", [
        case("1)\nimport os\nprint(1", "1"),
        case("1) + f(2", "1"),
        case("1", "1\nimport os"),
        case("1", "should be one"),
        case("1", "1", function="missing"),
    ]) == []


def test_calls_that_do_not_fit_the_signature_are_skipped():
    code = "def f(a: int, b=len([]), *, c=1): return a"
    cases = [case(i, "TypeError") for i in
             ("", "1", "1, 2", "1, 2, 3", "1, c=2", "1, d=2")]
    calls = [test["call"] for test in build_tests(code, cases)]
    assert calls == ["f(1)", "f(1, 2)", "f(1, c=2)"]


def test_generator_turns_json_values_into_python(monkeypatch):
    answers = [
        {"name": "n", "function": "f", "reason": "", "expected": expected,
         "arguments": {"a": "x-y", "rest": [1, None], "sep": "-"}}
        for expected in ("ab", "", "TypeError", [1, True], "False")
    ]
    schemas = []

    class FakeLLM:
        def with_structured_output(self, schema):
            schemas.append(schema)
            return self

        def invoke(self, prompt):
            return {"test_cases": answers + [{"name": "cut off"}]}

    monkeypatch.setattr(test_generator, "llm", FakeLLM())
    cases = test_generator.test_generator_agent(
        "", {"f": "a, *rest, sep='-'"}, "", "")

    assert {c["input"] for c in cases} == {"'x-y', 1, None, sep='-'"}
    assert [c["expected"] for c in cases] == ["'ab'", "''", "TypeError", "[1, True]", "False"]
    [schema] = schemas[0]["properties"]["test_cases"]["items"]["anyOf"]
    assert schema["properties"]["function"]["enum"] == ["f"]
    assert schema["properties"]["arguments"]["required"] == ["a", "sep", "rest"]


def test_comment_in_input_cannot_reach_the_file():
    [test] = build_tests("def f(x): return x", [case("1) # ", "1")])
    assert test["call"] == "f(1)"


@pytest.mark.skipif(sys.platform != "darwin", reason="sandbox is macOS only")
def test_sandbox_blocks_writes_home_reads_and_network(tmp_path):
    code = f"""
import os, socket
def write(): open({str(tmp_path / 'x')!r}, 'w')
def home(): os.listdir({str(Path.home())!r})
def network(): socket.create_connection(('127.0.0.1', 9), 1)
"""
    results = run(code, *[
        case("", "PermissionError", function=name)
        for name in ("write", "home", "network")
    ])
    assert [r["passed"] for r in results] == [True] * 3, results


@pytest.fixture
def fake_agents(monkeypatch):
    for name in ("planner_agent", "analysis_agent", "security_agent"):
        monkeypatch.setattr(workflow, name, lambda code: "text")
    monkeypatch.setattr(workflow, "reviewer_agent", lambda code, results: results)
    monkeypatch.setattr(workflow, "test_generator_agent",
                        lambda *args: [case("2", "4"), case("3", "7")])


def test_analyze_and_download(fake_agents):
    body = {"code": "def f(x): return x * 2"}

    data = client.post("/analyze", json=body).json()
    assert [r["passed"] for r in data["results"]] == [True, False]
    assert "PASSED: f(2)" in data["review"] and "FAILED: f(3)" in data["review"]
    assert "f(2)" in data["validated_tests"]
    assert "f(3)" not in data["validated_tests"]

    download = client.post("/generate-tests", json=body)
    assert download.text == data["validated_tests"]


@pytest.mark.parametrize("code", ["", "def f(:", "x = 1", "x" * 10_001])
def test_bad_code_is_rejected(code):
    assert client.post("/analyze", json={"code": code}).status_code == 422


def test_ollama_down_gives_503(fake_agents, monkeypatch):
    def fail(code):
        raise ConnectionError
    monkeypatch.setattr(workflow, "planner_agent", fail)
    response = client.post("/analyze", json={"code": "def f(): pass"})
    assert response.status_code == 503


def test_page_health_and_foreign_host():
    assert "TestPilot AI" in client.get("/").text
    assert client.get("/health").json() == {"status": "healthy"}
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 400
