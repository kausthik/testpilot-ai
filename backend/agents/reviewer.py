from agents.llm import llm


def reviewer_agent(code: str, test_results: str) -> str:

    prompt = f"""
You are the final quality reviewer for an AI software testing system.

The CODE is the source of truth. The tests below were really executed, so
their PASSED and FAILED results are facts.

Write a review of at most 150 words that covers:
1. For each FAILED test: is the expected value wrong, or does the code have a bug?
2. Important behavior of the code that no test covers.
3. Overall test quality: good, fair or poor.

Do not invent tests, results or validation rules.

CODE:
{code}

TEST RESULTS:
{test_results}
"""

    response = llm.invoke(prompt)

    return response.content
