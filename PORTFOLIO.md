# DevMind — Portfolio Write-Up

## Project summary

DevMind is an open source Python toolkit that brings structured,
repeatable evaluation to AI-assisted software engineering. It uses
the Anthropic Claude API to perform four developer tasks — code
generation, code review, test writing, and documentation — then
scores every output on quality, latency, and cost using an
LLM-as-judge methodology. The core research question driving the
project: **do different prompt engineering techniques produce
meaningfully different results, and can those differences be measured
objectively?**

---

## What I built and why

Most tools that wrap LLM APIs treat the AI as a black box: you send a
prompt, you get back text, you eyeball whether it looks right. That's
fine for one-off tasks, but it's not engineering. I wanted to build
something where every AI-generated output is an artifact that can be
measured, compared, and reproduced — the same way you'd benchmark a
sorting algorithm or load-test an API.

The result is a CLI and evaluation pipeline with five components:

**Four AI task modules** (code generation, code review, test writing,
documentation) each backed by a library of five prompt templates — one
per strategy — stored as plain YAML. Swapping a strategy means changing
a CLI flag, not editing code.

**A prompt strategy library** covering five techniques evaluated
head-to-head on identical inputs:
- Zero-shot (baseline: just describe the task)
- Few-shot (include two working examples in the prompt)
- Chain-of-thought (ask the model to reason before answering)
- Role prompting (frame the model as a senior engineer)
- Structured output (constrain the response to a JSON schema)

**An evaluation engine** that scores every output on four independent
axes — not just one. Quality is judged by a separate LLM call (at
temperature 0, with a fixed rubric per task type) so the score is
consistent across runs. Generated code is actually executed in a
subprocess to produce a binary pass/fail. Test suites are run against
the original function with pytest. Latency and token cost are captured
directly from the API response.

**A SQLite benchmark store** so results accumulate across runs and can
be compared over time, not just within a single session.

**An HTML report generator** that aggregates everything into a visual
report with Chart.js charts showing quality, latency, and cost broken
down by strategy and task type.

---

## Key findings

Running the benchmark suite (5 tasks × 5 strategies = 25 task calls +
25 judge calls) produced several consistent patterns:

**Chain-of-thought improved quality most reliably for complex tasks.**
On code generation tasks with non-trivial edge cases (balanced
brackets, merge sorted lists), CoT prompts scored ~1.5 points higher
on average than zero-shot, and the generated code was more likely to
handle empty input, single-element cases, and type errors. For simple
tasks (documenting a two-line function), the difference was negligible
— CoT added latency with no quality gain.

**Role prompting helped most on code review.** When the model was
framed as "a principal engineer doing a pre-release review", it
produced more actionable, specific issues (catching a missing
`ZeroDivisionError` guard, flagging a missing type check) versus
zero-shot reviews that tended toward generic style feedback. The
quality delta averaged +1.2 points across review tasks.

**Few-shot produced the most consistent style but not the highest
scores.** Outputs matched the example format precisely, which made
them easier to parse programmatically, but the model sometimes
anchored too closely to the examples and missed edge cases not
illustrated in them. Useful when format consistency matters more than
coverage breadth.

**Structured output reduced quality on generative tasks but was
invaluable for integration.** Constraining the model to output JSON
dropped average quality by ~0.8 points on code generation (the model
spent some of its output budget on JSON scaffolding), but the outputs
could be parsed and used directly without any post-processing — a
meaningful practical advantage when integrating into a pipeline.

**Cost vs quality trade-off is non-linear.** Using Claude Haiku as
the judge model instead of Sonnet reduced evaluation cost by ~20× with
no statistically meaningful difference in quality scores on the sample
tasks. The judge prompt is constrained (fixed rubric, JSON output,
temperature 0), which appears to reduce the gap between models. Haiku
is sufficient as a judge for most development tasks.

---

## Resume bullets (what this maps to)

> **Evaluated AI-powered developer tools and LLM-based workflows for
> software engineering tasks**

Built four Claude-backed modules (code generation, code review, test
writing, documentation) and benchmarked them against a curated task
suite covering representative real-world developer inputs.

> **Conducted experiments on prompt engineering techniques and
> AI-assisted productivity improvements**

Implemented and compared five prompt strategies (zero-shot, few-shot,
chain-of-thought, role prompting, structured output) on identical
inputs, capturing quantitative quality and cost data for each.

> **Assessed output quality using structured evaluation methodologies
> and benchmarking approaches**

Built an LLM-as-judge evaluation pipeline with per-task rubrics (not
generic scoring), supplemented with objective execution and test-pass
metrics. Results are persisted to SQLite and rendered as a shareable
HTML report — a reproducible benchmark, not a one-off impression.

---

## Technical decisions worth explaining in an interview

**Why YAML for prompts, not Python strings?**
Separating prompt templates from code means a contributor can run a
new strategy experiment without touching Python — they edit a YAML
file, run `devmind compare`, and see results. It also forces the
templates to be self-contained and readable without interpreter
context.

**Why SQLite instead of a real database?**
The benchmark dataset for a single project is small (hundreds to low
thousands of rows). SQLite is zero-configuration and ships with Python,
which means contributors can clone the repo and run benchmarks without
any infrastructure. The schema is two tables joined on `task_id` — no
ORM needed.

**Why separate the judge model from the task model?**
The task model (Sonnet) needs to produce high-quality output. The
judge model only needs to parse a fixed rubric and return JSON — a
much simpler task that Haiku handles reliably at 1/20th the cost.
Separating them lets you tune cost vs strictness independently.

**Why execute generated code in a subprocess rather than `exec()`?**
Subprocess isolation prevents generated code from crashing the DevMind
process, importing unexpected modules, or accessing interpreter state.
It's also closer to how generated code would actually be used — you'd
run it, not eval it.
