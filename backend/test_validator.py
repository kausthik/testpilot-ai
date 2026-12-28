import os
import subprocess
import sys
import tempfile
from pathlib import Path

from test_builder import build_test_file


TIMEOUT_SECONDS = 10


def sandbox_command(folder: str) -> list[str]:
    """Block network, writes outside `folder` and reads of the home folder."""

    # shortcut: only macOS is sandboxed, use a container before hosting this
    # or accepting code from other people.
    if sys.platform != "darwin":
        return []

    readable = " ".join(
        f'(subpath "{path}")'
        for path in {folder, sys.prefix, sys.base_prefix}
    )

    return ["sandbox-exec", "-p", f"""
        (version 1)
        (allow default)
        (deny network*)
        (deny file-write*)
        (allow file-write* (subpath "{folder}") (literal "/dev/null"))
        (deny file-read-data (subpath "{Path.home()}"))
        (allow file-read-data {readable})
    """]


def run_test(code: str, test: dict) -> dict:
    """Run one test in its own process, so a crash or hang stays contained."""

    with tempfile.TemporaryDirectory() as folder:

        folder = os.path.realpath(folder)
        path = Path(folder, "test_generated.py")
        path.write_text(build_test_file(code, [test]), encoding="utf-8")

        # The code under test must not see the server's secrets.
        env = {
            key: os.environ[key]
            for key in ("PATH", "SYSTEMROOT")
            if key in os.environ
        }
        env |= {"TMPDIR": folder, "TEMP": folder, "TMP": folder,
                "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"}

        try:
            result = subprocess.run(
                sandbox_command(folder) + [
                    sys.executable, "-m", "pytest",
                    f"{path}::{test['name']}",
                    "-q", "--tb=line", "-p", "no:cacheprovider",
                    f"--rootdir={folder}",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=TIMEOUT_SECONDS,
                cwd=folder,
                env=env,
            )
        except subprocess.TimeoutExpired:
            return {**test, "passed": False,
                    "error": f"Timed out after {TIMEOUT_SECONDS} seconds"}

        # A test that never ran (import error, sys.exit) must not count as passed.
        passed = result.returncode == 0 and "1 passed" in result.stdout

        return {**test, "passed": passed,
                "error": "" if passed else failure_reason(result, folder)}


def failure_reason(result: subprocess.CompletedProcess, folder: str) -> str:

    lines = [line.strip() for line in result.stdout.splitlines()]
    prefix = f"{folder}/test_generated.py:"
    reasons = [line for line in lines if line.startswith((prefix, "E "))]
    output = reasons or [l for l in lines + result.stderr.splitlines() if l]

    return (output[-1] if output else "The test did not run")[-300:].replace(
        prefix, "line "
    )
