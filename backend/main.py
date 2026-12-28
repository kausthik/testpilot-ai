from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, Response
from langchain_core.exceptions import OutputParserException
from ollama import ResponseError
from pydantic import BaseModel, Field

from graph.workflow import testpilot_graph
from test_builder import build_test_file, find_functions


app = FastAPI(
    title="TestPilot AI",
    description="Multi-Agent AI Software Testing Platform",
    version="1.0.0"
)


# Allow the Next.js frontend to communicate with FastAPI
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# This API runs submitted code, so other websites must not be able to reach it
# through a DNS name that points at this computer.
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["localhost", "127.0.0.1"],
)


class CodeRequest(BaseModel):
    code: str = Field(min_length=1, max_length=10_000)


def run_pipeline(code: str) -> dict:

    try:
        functions = find_functions(code)
    except (SyntaxError, ValueError) as error:
        raise HTTPException(422, f"This is not valid Python: {error}")

    if not functions:
        raise HTTPException(422, "No top-level Python function found to test.")

    try:
        result = testpilot_graph.invoke({"code": code, "functions": functions})

    except (ConnectionError, httpx.TransportError):
        raise HTTPException(
            503, "Cannot reach Ollama. Start it with: ollama serve"
        )

    except ResponseError as error:
        raise HTTPException(503, f"Ollama error: {error.error}")

    except OutputParserException:
        raise HTTPException(
            502, "The AI model returned an unusable answer. Please try again."
        )

    passed = [test for test in result["results"] if test["passed"]]

    return {**result, "validated_tests": build_test_file(code, passed)}


@app.get("/")
def root():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/health")
def health():
    return {
        "status": "healthy"
    }


@app.post("/analyze")
def analyze_code(request: CodeRequest):

    result = run_pipeline(request.code)

    return {
        key: result[key]
        for key in ("plan", "analysis", "test_cases", "security",
                    "results", "review", "validated_tests")
    }


@app.post("/generate-tests")
def generate_tests(request: CodeRequest):

    return Response(
        content=run_pipeline(request.code)["validated_tests"],
        media_type="text/x-python",
        headers={
            "Content-Disposition": 'attachment; filename="test_generated.py"'
        }
    )
