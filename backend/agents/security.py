from agents.llm import llm


def security_agent(code: str) -> str:
    prompt = f"""
You are the Security Agent in TestPilot AI.

Review the following code for potential security vulnerabilities.

Look for:
- Injection vulnerabilities
- Authentication/authorization issues
- Sensitive data exposure
- Unsafe input handling
- Insecure dependencies
- Hardcoded secrets
- Improper error handling
- Other security risks

For each finding provide:
- Severity
- Vulnerability
- Explanation
- Suggested mitigation

Report only issues you can point to in the code. If there are none, reply
exactly "No security issues found." Use at most 150 words.

Code:

{code}
"""

    response = llm.invoke(prompt)

    return response.content