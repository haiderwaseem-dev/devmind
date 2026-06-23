# Contributing to DevMind

Thanks for your interest in contributing! DevMind is an open source project
and welcomes contributions of all kinds: bug fixes, new prompt strategies,
new task modules, evaluation improvements, and documentation.

## Getting started

```bash
git clone https://github.com/your-username/devmind
cd devmind
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # add your ANTHROPIC_API_KEY
pytest tests/ -v       # all tests should pass before you start
```

## What you'll need

- Python 3.11+
- Your own [Anthropic API key](https://console.anthropic.com/settings/keys)
  (free to create, small cost per call — see the README for cost estimates)

## Ways to contribute

### Add a new prompt strategy

1. Add a new key to every YAML file in `devmind/prompts/` (codegen, review,
   testwriter, docwriter) following the existing format.
2. Add the new value to `PromptStrategy` in `devmind/models.py`.
3. That's it — `devmind compare` and `devmind benchmark` pick it up automatically.
4. Run the benchmark against `benchmarks/sample_tasks.yaml` and include the
   results table in your PR description so reviewers can see if it improves scores.

### Add a new task module

1. Create `devmind/modules/your_module.py` subclassing `BaseModule`.
2. Create `devmind/prompts/your_module.yaml` with all five strategy keys.
3. Register it in `devmind/orchestrator.py`.
4. Add a `TaskType` value in `devmind/models.py`.
5. Add a judge rubric for your task type in `devmind/evaluator.py`.
6. Add at least one test in `tests/`.

### Add benchmark tasks

Add entries to `benchmarks/sample_tasks.yaml` or create a new YAML file.
Good benchmark tasks are:
- Specific and unambiguous (clear correct answer)
- Representative of real developer work
- Not trivially easy or impossibly hard for an LLM

### Fix a bug or improve evaluation

Open an issue first if it's a significant change, so we can discuss the
approach before you write code.

## Code style

- Follow existing patterns — the codebase is intentionally uniform.
- Type hints on all public functions.
- Docstrings on modules and non-obvious functions.
- No external dependencies beyond what's in `pyproject.toml` without discussion.

## Pull request checklist

- [ ] `pytest tests/ -v` passes with no failures
- [ ] New code has corresponding tests
- [ ] `.env` is not committed (it's in `.gitignore`)
- [ ] PR description explains *what* changed and *why*
- [ ] If you added a prompt strategy: include benchmark comparison results

## Reporting issues

Open a GitHub issue with:
- What you ran (`devmind run ...` or `devmind benchmark ...`)
- What you expected
- What actually happened (paste the error output)
- Your Python version (`python --version`)

## License

By contributing, you agree that your contributions will be licensed under
the MIT License that covers this project.
