"""Builds the HTML benchmark report from stored results + eval scores."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

from jinja2 import Environment, FileSystemLoader

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


def _safe_mean(values: list[float]) -> float | None:
    clean = [v for v in values if v is not None]
    return round(mean(clean), 2) if clean else None


def summarize_by_strategy(rows: list[dict]) -> list[dict]:
    """Aggregate rows by prompt_strategy into summary stats."""
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[row["prompt_strategy"]].append(row)

    summary = []
    for strategy, items in grouped.items():
        summary.append({
            "strategy": strategy,
            "count": len(items),
            "avg_quality": _safe_mean([r["quality_score"] for r in items]),
            "avg_latency_ms": _safe_mean([r["latency_ms"] for r in items]),
            "avg_tokens": _safe_mean([r["total_tokens"] for r in items]),
            "avg_cost_usd": _safe_mean([r["cost_usd"] for r in items]),
            "error_count": sum(1 for r in items if r["error"]),
        })
    summary.sort(key=lambda s: (s["avg_quality"] or 0), reverse=True)
    return summary


def summarize_by_task_type(rows: list[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[row["task_type"]].append(row)

    summary = []
    for task_type, items in grouped.items():
        summary.append({
            "task_type": task_type,
            "count": len(items),
            "avg_quality": _safe_mean([r["quality_score"] for r in items]),
            "avg_latency_ms": _safe_mean([r["latency_ms"] for r in items]),
            "avg_cost_usd": _safe_mean([r["cost_usd"] for r in items]),
        })
    return summary


def generate_report(rows: list[dict], output_path: Path) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    by_strategy = summarize_by_strategy(rows)
    by_task_type = summarize_by_task_type(rows)

    total_cost = sum(r["cost_usd"] for r in rows if r["cost_usd"])
    total_calls = len(rows)
    total_errors = sum(1 for r in rows if r["error"])
    overall_avg_quality = _safe_mean([r["quality_score"] for r in rows])

    env = Environment(loader=FileSystemLoader(TEMPLATES_DIR))
    template = env.get_template("report.html.j2")

    html = template.render(
        rows=rows,
        by_strategy=by_strategy,
        by_task_type=by_task_type,
        total_cost=round(total_cost, 4),
        total_calls=total_calls,
        total_errors=total_errors,
        overall_avg_quality=overall_avg_quality,
        chart_data=json.dumps({
            "strategy_labels": [s["strategy"] for s in by_strategy],
            "strategy_quality": [s["avg_quality"] or 0 for s in by_strategy],
            "strategy_latency": [s["avg_latency_ms"] or 0 for s in by_strategy],
            "strategy_cost": [s["avg_cost_usd"] or 0 for s in by_strategy],
        }),
    )

    output_path.write_text(html)
    return output_path
