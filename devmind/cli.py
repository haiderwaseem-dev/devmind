"""DevMind CLI.

    devmind run codegen "a function that merges two sorted lists"
    devmind compare codegen "validate an email address"
    devmind benchmark benchmarks/tasks.yaml
    devmind report
"""

from __future__ import annotations

from pathlib import Path

import typer
import yaml
from rich.console import Console
from rich.table import Table

from devmind.client import ClaudeClient, DEFAULT_JUDGE_MODEL
from devmind.db import fetch_benchmark_rows, save_eval_score, save_result
from devmind.evaluator import Evaluator
from devmind.models import PromptStrategy, Task, TaskType
from devmind.orchestrator import Orchestrator

app = typer.Typer(help="AI-assisted development workflow CLI.")
console = Console()

# Shared option used by run, compare, benchmark
_JUDGE_MODEL_OPTION = typer.Option(
    None,
    "--judge-model", "-j",
    help=(
        f"Model used to score output quality. Defaults to {DEFAULT_JUDGE_MODEL} "
        "(cheap + fast). Pass 'claude-sonnet-4-6' for stricter scoring."
    ),
)


def _make_evaluator(orchestrator: Orchestrator, judge_model: str | None) -> Evaluator:
    """Build an Evaluator, using a separate judge model if specified."""
    if judge_model:
        judge_client = ClaudeClient(model=judge_model)
    else:
        judge_client = None  # Evaluator will use DEFAULT_JUDGE_MODEL
    return Evaluator(client=orchestrator.client, judge_client=judge_client)


@app.command()
def run(
    task_type: TaskType = typer.Argument(..., help="codegen | review | testwriter | docwriter"),
    input_text: str = typer.Argument(..., help="The spec, code, or function to act on"),
    strategy: PromptStrategy = typer.Option(PromptStrategy.ZERO_SHOT, "--strategy", "-s"),
    language: str = typer.Option("python", "--language", "-l"),
    evaluate: bool = typer.Option(True, "--evaluate/--no-evaluate", help="Run the evaluator after"),
    judge_model: str | None = _JUDGE_MODEL_OPTION,
):
    """Run a single AI task and print the result."""
    orchestrator = Orchestrator()
    task = Task(type=task_type, input_text=input_text, prompt_strategy=strategy, language=language)

    with console.status(f"[bold]Calling Claude ({strategy.value})..."):
        result = orchestrator.run(task)

    if not result.succeeded:
        console.print(f"[red]Error:[/red] {result.error}")
        raise typer.Exit(1)

    console.print(f"\n[bold cyan]── Output ({result.latency_ms:.0f}ms, "
                  f"{result.usage.total} tokens) ──[/bold cyan]\n")
    console.print(result.output_text)

    save_result(result)

    if evaluate:
        evaluator = _make_evaluator(orchestrator, judge_model)
        jm = judge_model or DEFAULT_JUDGE_MODEL
        with console.status(f"[bold]Scoring output (judge: {jm})..."):
            score = evaluator.evaluate(input_text, result)
        save_eval_score(score)
        console.print(f"\n[bold green]Quality:[/bold green] {score.quality_score}/10 "
                      f"— {score.quality_rationale}")
        console.print(f"[bold green]Cost:[/bold green] ${score.cost_usd:.5f}")
        console.print(f"[dim]Judge model: {jm}[/dim]")


@app.command()
def compare(
    task_type: TaskType = typer.Argument(...),
    input_text: str = typer.Argument(...),
    language: str = typer.Option("python", "--language", "-l"),
    judge_model: str | None = _JUDGE_MODEL_OPTION,
):
    """Run the SAME task through every prompt strategy and compare results.

    This is the core prompt-engineering experiment: one input, five
    strategies, side-by-side quality/cost/latency.
    """
    orchestrator = Orchestrator()
    evaluator = _make_evaluator(orchestrator, judge_model)
    jm = judge_model or DEFAULT_JUDGE_MODEL

    table = Table(title=f"Prompt strategy comparison — {task_type.value}  [judge: {jm}]")
    table.add_column("Strategy")
    table.add_column("Quality", justify="right")
    table.add_column("Latency (ms)", justify="right")
    table.add_column("Tokens", justify="right")
    table.add_column("Cost ($)", justify="right")

    for strategy in PromptStrategy:
        task = Task(type=task_type, input_text=input_text, prompt_strategy=strategy, language=language)
        with console.status(f"[bold]Running {strategy.value}..."):
            result = orchestrator.run(task)
            if not result.succeeded:
                table.add_row(strategy.value, "—", "—", "—", f"[red]{result.error[:30]}[/red]")
                continue
            save_result(result)
            score = evaluator.evaluate(input_text, result)
            save_eval_score(score)

        table.add_row(
            strategy.value,
            f"{score.quality_score:.1f}" if score.quality_score is not None else "—",
            f"{result.latency_ms:.0f}",
            str(result.usage.total),
            f"{score.cost_usd:.5f}",
        )

    console.print(table)


@app.command()
def benchmark(
    tasks_file: Path = typer.Argument(..., help="YAML file listing tasks to run"),
    strategies: list[PromptStrategy] = typer.Option(
        None, "--strategy", "-s", help="Limit to specific strategies (default: all)"
    ),
    judge_model: str | None = _JUDGE_MODEL_OPTION,
):
    """Run a full benchmark suite from a YAML task file across strategies."""
    if not tasks_file.exists():
        console.print(f"[red]File not found:[/red] {tasks_file}")
        raise typer.Exit(1)

    with open(tasks_file) as f:
        spec = yaml.safe_load(f)

    orchestrator = Orchestrator()
    evaluator = _make_evaluator(orchestrator, judge_model)
    jm = judge_model or DEFAULT_JUDGE_MODEL
    run_strategies = strategies or list(PromptStrategy)

    items = spec.get("tasks", [])
    total = len(items) * len(run_strategies)
    console.print(
        f"[bold]Running {len(items)} tasks × {len(run_strategies)} strategies "
        f"= {total} calls[/bold]  [dim](judge: {jm})[/dim]\n"
    )

    with typer.progressbar(length=total, label="Benchmarking") as progress:
        for item in items:
            task_type = TaskType(item["type"])
            input_text = item["input"]
            language = item.get("language", "python")
            source_for_tests = item.get("source")

            for strategy in run_strategies:
                task = Task(
                    type=task_type,
                    input_text=input_text,
                    prompt_strategy=strategy,
                    language=language,
                )
                result = orchestrator.run(task)
                if result.succeeded:
                    save_result(result)
                    score = evaluator.evaluate(input_text, result, source_for_tests=source_for_tests)
                    save_eval_score(score)
                else:
                    save_result(result)
                progress.update(1)

    console.print(
        "\n[bold green]Benchmark complete.[/bold green] "
        "Run `devmind report` to generate the HTML report."
    )


@app.command()
def report(
    output: Path = typer.Option(Path("reports/benchmark_report.html"), "--output", "-o"),
):
    """Generate an HTML report from all stored benchmark data."""
    from devmind.report import generate_report

    rows = fetch_benchmark_rows()
    if not rows:
        console.print("[yellow]No benchmark data found. Run `devmind benchmark` first.[/yellow]")
        raise typer.Exit(1)

    path = generate_report(rows, output)
    console.print(f"[bold green]Report written to:[/bold green] {path}")


@app.command()
def history(limit: int = typer.Option(20, "--limit", "-n")):
    """Print recent results as a table."""
    rows = fetch_benchmark_rows()[:limit]
    if not rows:
        console.print("[yellow]No data yet.[/yellow]")
        return

    table = Table(title="Recent runs")
    table.add_column("Task")
    table.add_column("Strategy")
    table.add_column("Quality", justify="right")
    table.add_column("Latency", justify="right")
    table.add_column("Cost", justify="right")

    for row in rows:
        table.add_row(
            row["task_type"],
            row["prompt_strategy"],
            f"{row['quality_score']:.1f}" if row["quality_score"] else "—",
            f"{row['latency_ms']:.0f}ms" if row["latency_ms"] else "—",
            f"${row['cost_usd']:.5f}" if row["cost_usd"] else "—",
        )
    console.print(table)


if __name__ == "__main__":
    app()
