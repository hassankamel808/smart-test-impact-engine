"""Command-line interface for the Smart Test Impact Engine."""
from enum import Enum
from pathlib import Path
from typing import List, Optional

import typer

from . import __version__
from .display import render_decisions
from .engines import (
    EngineError,
    MockSelectionEngine,
    RealSelectionEngine,
    SelectionEngine,
)
from .summary import build_summary, render_terminal_summary, save_summary
from .validation import (
    collect_changed_files,
    validate_git_revisions,
    validate_repo,
    validate_revision_text,
)

app = typer.Typer(help="Smart Test Impact Engine CLI", no_args_is_help=True)

DEFAULT_FIXTURE = Path("fixtures/selection_mock.json")


class Source(str, Enum):
    mock = "mock"
    real = "real"


class OutputFormat(str, Enum):
    terminal = "terminal"
    json = "json"


def _resolve_fixture(fixture: Optional[Path]) -> Path:
    if fixture is not None:
        return fixture
    if DEFAULT_FIXTURE.exists():
        return DEFAULT_FIXTURE
    # Fall back to the project root (works for editable installs).
    return Path(__file__).resolve().parents[2] / DEFAULT_FIXTURE


def _fail(message: str) -> None:
    typer.secho(f"Error: {message}", fg=typer.colors.RED, err=True)
    raise typer.Exit(code=1)


@app.callback()
def main() -> None:
    """Smart Test Impact Engine CLI."""


@app.command()
def version() -> None:
    """Print the version."""
    typer.echo(__version__)


@app.command()
def run(
    repo: Path = typer.Option(..., help="Repository path"),
    base: str = typer.Option(..., help="Base commit SHA"),
    head: str = typer.Option(..., help="Head commit SHA"),
    changed_file: Optional[List[str]] = typer.Option(
        None, help="Changed file path. Can be repeated."
    ),
    changed_files_file: Optional[Path] = typer.Option(
        None, help="Text file with one changed path per line."
    ),
    source: Source = typer.Option(Source.mock, help="Where results come from."),
    output_format: OutputFormat = typer.Option(
        OutputFormat.terminal, "--format", help="Output format."
    ),
    output: Optional[Path] = typer.Option(
        None, help="Save the JSON summary here (requires --format json)."
    ),
    mode: str = typer.Option("default", help="Selection strategy (passed to the engine)."),
    fixture: Optional[Path] = typer.Option(
        None, help="Mock fixture to load (mock source only)."
    ),
) -> None:
    """Run test selection for a change between BASE and HEAD."""
    # ---- validate inputs ----
    validate_repo(repo)
    base = validate_revision_text("base", base)
    head = validate_revision_text("head", head)
    changed_files = collect_changed_files(changed_file, changed_files_file)
    if output is not None and output_format != OutputFormat.json:
        raise typer.BadParameter("--output requires --format json", param_hint="--output")

    # ---- pick engine ----
    engine: SelectionEngine
    if source == Source.mock:
        engine = MockSelectionEngine(_resolve_fixture(fixture))
    else:
        validate_git_revisions(repo, base, head)  # real mode validates commits
        engine = RealSelectionEngine()

    # ---- run ----
    try:
        result = engine.select(str(repo), base, head, changed_files, mode)
    except NotImplementedError as exc:
        _fail(f"--source {source.value}: {exc}")
    except EngineError as exc:
        _fail(str(exc))

    # The CLI, not the engine/fixture, decides what the source label is.
    summary = build_summary(result, str(repo), base, head, changed_files, source.value)

    # ---- report ----
    if output_format == OutputFormat.json:
        if output is not None:
            save_summary(summary, output)
            typer.echo(f"Result source: {source.value.upper()}")
            if summary["is_simulated"]:
                typer.echo("WARNING: Results are simulated.")
            typer.echo(f"Summary saved to {output}")
        else:
            import json

            typer.echo(json.dumps(summary, indent=4))
    else:
        typer.echo(render_decisions(result, source.value))
        typer.echo(render_terminal_summary(summary))


if __name__ == "__main__":
    app()
