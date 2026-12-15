"""EvalFrame CLI for CI/CD suite execution and local workbench serving."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Optional

import typer
import uvicorn
from rich.console import Console
from rich.table import Table

from evalframe.config import Settings
from evalframe.engine.runner import EvalRunner
from evalframe.storage.run_store import RunStore, create_db_engine, init_db
from evalframe.storage.yaml_store import YamlStore

app = typer.Typer(name="evalframe", help="DeepEval + LangSmith evaluation framework CLI.")
console = Console()


def _make_runner(data_dir: Optional[Path] = None) -> tuple[Settings, YamlStore, RunStore, EvalRunner]:
    settings = Settings(evalframe_data_dir=data_dir) if data_dir else Settings()
    engine = create_db_engine(settings.db_url)
    init_db(engine)
    yaml_store = YamlStore(settings.datasets_dir, settings.suites_dir)
    run_store = RunStore(engine)
    runner = EvalRunner(settings=settings, yaml_store=yaml_store, run_store=run_store)
    return settings, yaml_store, run_store, runner


@app.command("serve")
def serve(
    host: str = typer.Option("127.0.0.1", help="Bind host"),
    port: int = typer.Option(8000, help="Bind port"),
    reload: bool = typer.Option(False, help="Enable auto-reload for development"),
) -> None:
    """Start the EvalFrame FastAPI server (and built UI if available)."""
    uvicorn.run("evalframe.api.app:app", host=host, port=port, reload=reload)


@app.command("list-suites")
def list_suites(data_dir: Optional[Path] = typer.Option(None, help="Workspace directory")) -> None:
    """List all YAML evaluation suites in the workspace."""
    _, yaml_store, _, _ = _make_runner(data_dir)
    suites = yaml_store.list_suites()
    table = Table(title="EvalFrame Suites")
    table.add_column("ID", style="cyan")
    table.add_column("Name")
    table.add_column("Dataset")
    table.add_column("Target")
    table.add_column("Judge")
    table.add_column("Metrics", justify="right")
    for s in suites:
        table.add_row(
            s.id,
            s.name,
            s.dataset_id,
            s.target_type.value,
            f"{s.judge_provider.value}:{s.judge_model}",
            str(s.metric_count),
        )
    console.print(table)


@app.command("list-datasets")
def list_datasets(data_dir: Optional[Path] = typer.Option(None, help="Workspace directory")) -> None:
    """List all Golden datasets in the workspace."""
    _, yaml_store, _, _ = _make_runner(data_dir)
    datasets = yaml_store.list_datasets()
    table = Table(title="EvalFrame Datasets")
    table.add_column("ID", style="cyan")
    table.add_column("Name")
    table.add_column("Goldens", justify="right")
    table.add_column("Format")
    for d in datasets:
        table.add_row(d.id, d.name, str(d.golden_count), d.format)
    console.print(table)


@app.command("run")
def run_suite(
    suite_id: str = typer.Argument(..., help="Suite ID or YAML stem name to run"),
    run_name: Optional[str] = typer.Option(None, "--name", help="Custom name for this run"),
    min_pass_rate: float = typer.Option(1.0, "--min-pass-rate", help="Minimum pass rate (0.0-1.0) to exit 0"),
    max_cases: Optional[int] = typer.Option(None, "--max-cases", help="Limit number of Goldens evaluated"),
    no_langsmith: bool = typer.Option(False, "--no-langsmith", help="Disable LangSmith tracing for this run"),
    data_dir: Optional[Path] = typer.Option(None, help="Workspace directory"),
) -> None:
    """Execute an evaluation suite and exit non-zero if pass rate is below --min-pass-rate."""
    _, _, _, runner = _make_runner(data_dir)
    detail = asyncio.run(
        runner.run_suite(
            suite_id=suite_id,
            run_name=run_name,
            langsmith_enabled=not no_langsmith if no_langsmith else None,
            max_cases=max_cases,
        )
    )

    table = Table(title=f"Run: {detail.run_name} ({detail.id}) — {detail.status.upper()}")
    table.add_column("#", justify="right")
    table.add_column("Golden ID")
    table.add_column("Input", max_width=40)
    table.add_column("Status")
    table.add_column("Scores")
    table.add_column("LangSmith")

    for c in detail.cases:
        score_str = ", ".join(
            f"{m.metric_name}: {m.score if m.score is not None else 'ERR'}"
            for m in c.metric_scores
        )
        status_markup = "[green]PASS[/green]" if c.passed else "[red]FAIL[/red]"
        table.add_row(
            str(c.case_index + 1),
            c.golden_id,
            c.input[:40],
            status_markup,
            score_str,
            c.langsmith_trace_url or "-",
        )

    console.print(table)
    console.print(
        f"Pass rate: [bold]{detail.pass_rate * 100:.1f}%[/bold] "
        f"({detail.passed_cases}/{detail.total_cases}) | Averages: {detail.metric_averages}"
    )

    if detail.status != "completed" or detail.pass_rate < min_pass_rate:
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
