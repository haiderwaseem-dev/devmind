# DevMind

AI-assisted development workflow toolkit. Uses Claude to generate code,
review code, write tests, and write documentation — then evaluates and
benchmarks every output using structured, repeatable methodology
(LLM-as-judge quality scoring, execution checks, test pass rates,
latency, and token cost).

Built to demonstrate:
- Evaluation of AI-powered developer tooling for real SWE tasks
- Prompt engineering experiments (zero-shot, few-shot, chain-of-thought,
  role prompting, structured output) compared head-to-head
- Structured evaluation methodology and benchmarking, not vibes

## Setup

```bash
git clone <your-repo-url>
cd devmind
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

cp .env.example .env
# edit .env and add your ANTHROPIC_API_KEY
```

## Usage

**Run a single task:**
```bash
devmind run codegen "a function that merges two sorted lists" --strategy chain_of_thought
devmind run review "def get(d, k): return d[k]"
devmind run testwriter "def divide(a, b): return a / b"
devmind run docwriter "def fib(n): return n if n <= 1 else fib(n-1) + fib(n-2)"
```

**Compare every prompt strategy on the same input:**
```bash
devmind compare codegen "a function that validates an email address"
```
Prints a table: strategy, quality score, latency, tokens, cost.

**Run a full benchmark suite:**
```bash
devmind benchmark benchmarks/sample_tasks.yaml
devmind report
```
Opens `reports/benchmark_report.html` — a self-contained report with
charts comparing strategies on quality, latency, and cost.

**View recent run history:**
```bash
devmind history
```

## How evaluation works

Every output is scored on four independent axes (see `devmind/evaluator.py`):

1. **Quality** — a *separate* Claude call acts as judge, scoring 1-10
   against a fixed rubric specific to the task type (correctness for
   codegen, issue-catching for review, coverage for tests, accuracy for
   docs). Judge temperature is 0 for consistency.
2. **Execution** — generated code for `codegen` tasks is actually run
   in a subprocess to confirm it doesn't crash.
3. **Test pass rate** — generated tests for `testwriter` tasks are run
   against the original function with pytest, in isolation.
4. **Cost & latency** — captured directly from the API call, no
   estimation.

## Architecture

```
devmind/
├── cli.py            # Typer commands: run, compare, benchmark, report, history
├── orchestrator.py   # Routes a Task to the right module
├── modules/           # codegen, review, testwriter, docwriter (thin, share base.py)
├── prompts/            # YAML prompt templates, one file per module, one key per strategy
├── client.py          # Anthropic API wrapper — captures latency + token usage on every call
├── evaluator.py        # LLM-as-judge scoring + code execution + test running
├── db.py               # SQLite persistence
├── report.py + templates/  # HTML report generation (Jinja2 + Chart.js)
└── models.py           # Pydantic schema shared by everything: Task, Result, EvalScore
```

## Adding a new prompt strategy

Add a new key to each YAML file in `devmind/prompts/` and a matching
value to the `PromptStrategy` enum in `devmind/models.py`. No code
changes needed elsewhere — `compare` and `benchmark` pick it up
automatically.

## Tests

```bash
pytest tests/ -v
```
Covers model validation, prompt rendering, code execution checking,
and report aggregation — no API key required to run these.
