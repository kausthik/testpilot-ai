import ast

from agents.llm import llm
from test_builder import exception_name


SCALARS = [{"type": t} for t in ("string", "integer", "number", "boolean", "null")]
LIST = {"type": "array", "items": {"anyOf": SCALARS}}
VALUE = {"anyOf": SCALARS + [
    {"type": "array", "items": {"anyOf": SCALARS + [LIST]}},
    {"type": "object", "additionalProperties": {"anyOf": SCALARS + [LIST]}},
]}


def case_schema(name: str, parameters: str) -> dict:

    args = ast.parse(f"def f({parameters}): pass").body[0].args
    names = [arg.arg for arg in args.posonlyargs + args.args + args.kwonlyargs]
    values = {name: VALUE for name in names}

    if args.vararg:
        values[args.vararg.arg] = {"type": "array", "items": VALUE}

    fields = {
        "name": {"type": "string"},
        "function": {"type": "string", "enum": [name]},
        "arguments": {
            "type": "object",
            "properties": values,
            "required": list(values),
        },
        "expected": VALUE,
        "reason": {"type": "string"},
    }

    return {"type": "object", "properties": fields, "required": list(fields)}


def answer_schema(functions: dict[str, str]) -> dict:
    """Ollama enforces this, so names and arguments fit the real functions."""

    cases = [case_schema(*function) for function in functions.items()]

    return {
        "title": "TestCases",
        "type": "object",
        "properties": {
            "test_cases": {
                "type": "array",
                "items": {"anyOf": cases},
                "minItems": 5,
                "maxItems": 8,
            }
        },
        "required": ["test_cases"],
    }


def argument_source(parameters: str, values: dict) -> str:
    """Python source for the arguments: {"a": 1, "b": "x"} becomes 1, 'x'."""

    args = ast.parse(f"def f({parameters}): pass").body[0].args
    parts = [repr(values[arg.arg]) for arg in args.posonlyargs + args.args]

    if args.vararg:
        parts += map(repr, values[args.vararg.arg])

    parts += [f"{arg.arg}={values[arg.arg]!r}" for arg in args.kwonlyargs]

    return ", ".join(parts)


def test_generator_agent(
    code: str,
    functions: dict[str, str],
    plan: str,
    analysis: str
) -> list[dict]:

    signatures = "\n".join(
        f"  {name}({parameters})" for name, parameters in functions.items()
    )

    prompt = f"""
You are a senior Python software test engineer.

Generate 5-8 test cases for the EXACT code provided.

CRITICAL:
The CODE is the source of truth.
The PLAN and ANALYSIS are supporting information and may contain mistakes.

Fields of each test case:
- name: short test name
- function: the name of the function to call. The functions are:
{signatures}
- arguments: a value for every parameter
- expected: the exact value the function returns. If the call raises, the
  exception class name, such as "ValueError".
- reason: why this test matters

Rules:
- Work out each expected value by following the code step by step.
- Never invent validation rules, exceptions or type restrictions.
- Python integers do not overflow. Floats, NaN and infinity are valid numbers.
- Expect an exception only when the code or Python itself really raises it.
- Cover normal inputs, boundaries, edge cases and invalid inputs.
- Cover every function.

CODE:
{code}

PLAN:
{plan}

ANALYSIS:
{analysis}
"""

    result = llm.with_structured_output(answer_schema(functions)).invoke(prompt)
    test_cases = []

    for case in result.get("test_cases", []):

        try:
            expected = case["expected"]
            # The model often writes these as text.
            if expected in ("True", "False", "None"):
                expected = ast.literal_eval(expected)
            is_exception = isinstance(expected, str) and exception_name(expected)

            test_cases.append({
                "name": case["name"],
                "function": case["function"],
                "input": argument_source(
                    functions[case["function"]], case["arguments"]
                ),
                "expected": expected if is_exception else repr(expected),
                "reason": case["reason"],
            })

        except KeyError:  # the answer was cut off at the token limit
            continue

    return test_cases
