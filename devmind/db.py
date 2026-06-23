"""SQLite persistence for Results and EvalScores.

Kept deliberately simple (raw sqlite3, no ORM) since the schema is
small and stable — two tables, joined on task_id when building reports.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from devmind.models import EvalScore, PromptStrategy, Result, TaskType

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "benchmarks" / "devmind.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS results (
    task_id TEXT PRIMARY KEY,
    task_type TEXT NOT NULL,
    prompt_strategy TEXT NOT NULL,
    output_text TEXT NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    latency_ms REAL NOT NULL,
    model TEXT NOT NULL,
    timestamp REAL NOT NULL,
    error TEXT
);

CREATE TABLE IF NOT EXISTS eval_scores (
    result_task_id TEXT PRIMARY KEY,
    quality_score REAL,
    quality_rationale TEXT,
    runs_successfully INTEGER,
    tests_passed INTEGER,
    tests_failed INTEGER,
    latency_ms REAL,
    total_tokens INTEGER,
    cost_usd REAL,
    pass_rate REAL,
    FOREIGN KEY (result_task_id) REFERENCES results (task_id)
);
"""


@contextmanager
def _connect(db_path: Path = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: Path = DEFAULT_DB_PATH) -> None:
    with _connect(db_path) as conn:
        conn.executescript(SCHEMA)


def save_result(result: Result, db_path: Path = DEFAULT_DB_PATH) -> None:
    init_db(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO results
            (task_id, task_type, prompt_strategy, output_text, input_tokens,
             output_tokens, latency_ms, model, timestamp, error)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                result.task_id,
                result.task_type.value,
                result.prompt_strategy.value,
                result.output_text,
                result.usage.input_tokens,
                result.usage.output_tokens,
                result.latency_ms,
                result.model,
                result.timestamp,
                result.error,
            ),
        )


def save_eval_score(score: EvalScore, db_path: Path = DEFAULT_DB_PATH) -> None:
    init_db(db_path)
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO eval_scores
            (result_task_id, quality_score, quality_rationale, runs_successfully,
             tests_passed, tests_failed, latency_ms, total_tokens, cost_usd, pass_rate)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                score.result_task_id,
                score.quality_score,
                score.quality_rationale,
                None if score.runs_successfully is None else int(score.runs_successfully),
                score.tests_passed,
                score.tests_failed,
                score.latency_ms,
                score.total_tokens,
                score.cost_usd,
                score.pass_rate,
            ),
        )


def fetch_benchmark_rows(db_path: Path = DEFAULT_DB_PATH) -> list[dict]:
    """Join results + eval_scores for reporting. Returns plain dicts."""
    init_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT r.task_id, r.task_type, r.prompt_strategy, r.model,
                   r.timestamp, r.error,
                   e.quality_score, e.quality_rationale, e.runs_successfully,
                   e.tests_passed, e.tests_failed, e.latency_ms,
                   e.total_tokens, e.cost_usd, e.pass_rate
            FROM results r
            LEFT JOIN eval_scores e ON r.task_id = e.result_task_id
            ORDER BY r.timestamp DESC
            """
        ).fetchall()
        return [dict(row) for row in rows]
