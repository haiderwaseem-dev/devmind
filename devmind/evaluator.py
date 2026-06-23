"""Evaluation engine.

Scores a Result on four axes:
  1. Quality   — Claude judges its own (or another run's) output, 1-10,
                 using a fixed rubric so scores are comparable across runs.
  2. Execution — for codegen/testwriter, does the code actually run?
  3. Tests     — for testwriter, do the generated tests pass against
                 the original function?
  4. Cost/latency — pulled straight off the Result, no extra API calls.

Quality scoring uses an LLM-as-judge approach: a fixed rubric is sent
to Claude in a *separate* call from the one that produced the output,
asking it to score against criteria specific to the task type. This
is the "structured evaluation methodology" referenced in the resume
bullet — a judge prompt, not a vibe check.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from devmind.client import ClaudeClient
from devmind.models import EvalScore, Result, TaskType

JUDGE_RUBRICS = {
    TaskType.CODEGEN: """Score this generated code 1-10 on:
- Correctness: does it fulfill the spec?
- Edge case handling
- Readability and idiomatic style
Give a single overall integer score and a one-sentence rationale.""",
    TaskType.REVIEW: """Score this code review 1-10 on:
- Did it catch real, substantive issues (not just style nitpicks)?
- Are the issues actionable and correctly diagnosed?
- Is it appropriately concise?
Give a single overall integer score and a one-sentence rationale.""",
    TaskType.TESTWRITER: """Score this test suite 1-10 on:
- Coverage of normal cases AND edge cases
- Correctness (would these tests actually pass against correct code?)
- Use of clear, idiomatic pytest patterns
Give a single overall integer score and a one-sentence rationale.""",
    TaskType.DOCWRITER: """Score this documentation 1-10 on:
- Accuracy (does it correctly describe what the code does?)
- Completeness (params, returns, exceptions covered)
- Clarity for a reader unfamiliar with the code
Give a single overall integer score and a one-sentence rationale.""",
}

JUDGE_SYSTEM = """You are an impartial evaluator of AI-generated developer
outputs. You will be shown the original task input and the AI's output.
Apply the rubric strictly. Respond ONLY with valid JSON, no markdown
fences, no other text:
{{"score": <integer 1-10>, "rationale": "<one sentence>"}}

Rubric:
{rubric}"""


class Evaluator:
    def __init__(
        self,
        client: ClaudeClient | None = None,
        judge_client: ClaudeClient | None = None,
    ):
        from devmind.client import DEFAULT_JUDGE_MODEL

        self.client = client or ClaudeClient()
        # Judge uses Haiku by default — ~20x cheaper than Sonnet and fast.
        # Override with judge_client=ClaudeClient("claude-sonnet-4-6") for stricter scoring.
        self.judge_client = judge_client or ClaudeClient(model=DEFAULT_JUDGE_MODEL)

    # ---- Quality (LLM-as-judge) ----------------------------------------

    def judge_quality(self, task_input: str, result: Result) -> tuple[float | None, str | None]:
        if not result.succeeded:
            return None, "Skipped: result had an execution error."

        rubric = JUDGE_RUBRICS.get(result.task_type, "Score this output 1-10 for overall quality.")
        system = JUDGE_SYSTEM.format(rubric=rubric)
        user = f"TASK INPUT:\n{task_input}\n\nAI OUTPUT:\n{result.output_text}"

        try:
            text, _usage, _latency = self.judge_client.complete(system, user, temperature=0.0)
            cleaned = re.sub(r"^```(json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
            parsed = json.loads(cleaned)
            return float(parsed["score"]), parsed.get("rationale")
        except Exception as exc:  # noqa: BLE001
            return None, f"Judge call failed: {exc}"

    # ---- Execution check (codegen) --------------------------------------

    @staticmethod
    def check_runs(code: str, timeout: int = 10) -> tuple[bool, str | None]:
        """Attempt to import/execute the code in a subprocess. Returns
        (ran_ok, error_message). Strips markdown fences if present.
        """
        code = _strip_fences(code)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
            f.write(code)
            path = f.name
        try:
            proc = subprocess.run(
                [sys.executable, path],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if proc.returncode == 0:
                return True, None
            return False, proc.stderr[-2000:]
        except subprocess.TimeoutExpired:
            return False, "Execution timed out"
        except Exception as exc:  # noqa: BLE001
            return False, str(exc)
        finally:
            Path(path).unlink(missing_ok=True)

    # ---- Test pass/fail (testwriter) -------------------------------------

    @staticmethod
    def run_tests(source_code: str, test_code: str, timeout: int = 15) -> tuple[int, int, str | None]:
        """Run generated pytest tests against the original source code in
        an isolated temp dir. Returns (passed, failed, error_output).
        """
        source_code = _strip_fences(source_code)
        test_code = _strip_fences(test_code)

        with tempfile.TemporaryDirectory() as tmpdir:
            src_path = Path(tmpdir) / "solution.py"
            test_path = Path(tmpdir) / "test_solution.py"
            src_path.write_text(source_code)
            # Ensure the test file imports from solution if it doesn't already
            if "from solution import" not in test_code and "import solution" not in test_code:
                test_code = f"from solution import *\n{test_code}"
            test_path.write_text(test_code)

            try:
                proc = subprocess.run(
                    [
                        sys.executable, "-m", "pytest", str(test_path),
                        "-v", "--tb=short", "--no-header", "-p", "no:cacheprovider",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    cwd=tmpdir,
                )
                output = proc.stdout + proc.stderr
                # Count only the per-test result lines (e.g.
                # "test_solution.py::test_add PASSED"), not the summary
                # line at the bottom which also contains these words.
                passed = len(re.findall(r"^.*::\S+ PASSED", output, re.MULTILINE))
                failed = len(re.findall(r"^.*::\S+ FAILED", output, re.MULTILINE))
                return passed, failed, None if proc.returncode in (0, 1) else output[-2000:]
            except subprocess.TimeoutExpired:
                return 0, 0, "Test execution timed out"
            except Exception as exc:  # noqa: BLE001
                return 0, 0, str(exc)

    # ---- Orchestration ----------------------------------------------------

    def evaluate(self, task_input: str, result: Result, source_for_tests: str | None = None) -> EvalScore:
        """Run the full evaluation pipeline for one Result and return an
        EvalScore ready to persist. source_for_tests is required only
        for TESTWRITER results (the original function the tests target).
        """
        quality_score, rationale = self.judge_quality(task_input, result)

        runs_ok = None
        tests_passed = None
        tests_failed = None
        pass_rate = None

        if result.succeeded and result.task_type == TaskType.CODEGEN:
            runs_ok, err = self.check_runs(result.output_text)
            if not runs_ok and rationale:
                rationale = f"{rationale} [exec error: {err[:200]}]" if err else rationale

        if result.succeeded and result.task_type == TaskType.TESTWRITER and source_for_tests:
            tests_passed, tests_failed, err = self.run_tests(source_for_tests, result.output_text)
            total = tests_passed + tests_failed
            pass_rate = (tests_passed / total) if total > 0 else None

        cost = self.client.cost_usd(result.usage)

        return EvalScore(
            result_task_id=result.task_id,
            quality_score=quality_score,
            quality_rationale=rationale,
            runs_successfully=runs_ok,
            tests_passed=tests_passed,
            tests_failed=tests_failed,
            latency_ms=result.latency_ms,
            total_tokens=result.usage.total,
            cost_usd=cost,
            pass_rate=pass_rate,
        )


def _strip_fences(text: str) -> str:
    """Remove ```python / ``` markdown fences AI output commonly includes."""
    text = text.strip()
    text = re.sub(r"^```(?:python|py)?\n", "", text)
    text = re.sub(r"\n```$", "", text)
    return text
