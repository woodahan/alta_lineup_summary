from __future__ import annotations

from collections import Counter

import typer

from .aggregate import process_player
from .config import Settings, load_settings
from .io import IoBackend, build_sheet_backend
from .sources import T2Adapter, UltimateAdapter, UstaAdapter
from .sources.base import SourceAdapter

app = typer.Typer(help="ALTA ratings aggregation CLI")


@app.callback()
def main() -> None:
    """ALTA ratings aggregation commands."""


def _build_adapters(settings: Settings) -> list[SourceAdapter]:
    adapters: list[SourceAdapter] = [
        T2Adapter(
            username=settings.t2.username,
            password=settings.t2.password,
            login_url=settings.t2.login_url,
            search_url=settings.t2.search_url,
            cache_dir=settings.cache_dir,
        ),
        UltimateAdapter(
            username=settings.ultimate.username,
            password=settings.ultimate.password,
            login_url=settings.ultimate.login_url,
            search_url=settings.ultimate.search_url,
            cache_dir=settings.cache_dir,
        ),
    ]

    if settings.usta.search_url:
        adapters.append(
            UstaAdapter(
                username=settings.usta.username,
                password=settings.usta.password,
                login_url=settings.usta.login_url,
                search_url=settings.usta.search_url,
                cache_dir=settings.cache_dir,
            )
        )
    return adapters


def _validate_required_auth(adapters: list[SourceAdapter]) -> None:
    for adapter in adapters:
        adapter.load_cached_cookies()
        if not adapter.required_auth:
            continue
        try:
            ok, message = adapter.authenticate()
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"{adapter.source_name} auth request failed: {exc}") from exc
        if not ok:
            raise RuntimeError(f"{adapter.source_name} auth failed: {message}")


@app.command()
def run(
    io_backend: IoBackend = typer.Option(
        "google",
        "--io-backend",
        help="Sheet backend to use: 'google' or 'local'",
    ),
    sheet_id: str | None = typer.Option(None, help="Override GOOGLE_SHEET_ID from env"),
    local_workbook: str | None = typer.Option(
        None, "--local-workbook", help="Override LOCAL_WORKBOOK_PATH for local backend"
    ),
    verbose: bool = typer.Option(True, "--verbose/--quiet", help="Show step-by-step progress logs"),
) -> None:
    try:
        def log(message: str) -> None:
            if verbose:
                typer.echo(message)

        log("Loading configuration...")
        settings = load_settings()
        log("Building source adapters...")
        adapters = _build_adapters(settings)
        log(f"Using sources: {', '.join(adapter.source_name for adapter in adapters)}")

        log("Validating required source authentication...")
        _validate_required_auth(adapters)
        log("Authentication complete.")

        log(f"Connecting to {io_backend} sheet backend...")
        sheets = build_sheet_backend(
            settings,
            io_backend=io_backend,
            sheet_id_override=sheet_id,
            local_workbook_override=local_workbook,
        )

        jobs = sheets.list_input_jobs()
        log(f"Found {len(jobs)} input worksheet(s): {', '.join(job.input_tab for job in jobs)}")

        counts: Counter[str] = Counter()
        processed_tabs = 0
        processed_rows = 0
        for job_idx, job in enumerate(jobs, start=1):
            log(f"[{job_idx}/{len(jobs)}] Reading input rows from '{job.input_tab}' worksheet...")
            players = sheets.read_input(job.input_tab)
            if not players:
                typer.echo(f"No valid input rows found in {job.input_tab} sheet.")
                log(f"[{job_idx}/{len(jobs)}] Writing empty results to '{job.output_tab}' worksheet...")
                sheets.write_output([], job.output_tab)
                processed_tabs += 1
                continue
            log(f"[{job_idx}/{len(jobs)}] Loaded {len(players)} player row(s).")

            output_rows = []
            for player_idx, player in enumerate(players, start=1):
                log(
                    f"[{job.input_tab} {player_idx}/{len(players)}] "
                    f"Processing {player.first_name} {player.last_name}..."
                )
                row = process_player(query=player, adapters=adapters)
                output_rows.append(row)
                counts[row.status] += 1
                log(f"[{job.input_tab} {player_idx}/{len(players)}] Status={row.status}")

            log(f"[{job_idx}/{len(jobs)}] Writing results to '{job.output_tab}' worksheet...")
            sheets.write_output(output_rows, job.output_tab)
            log(f"[{job_idx}/{len(jobs)}] Output write complete.")
            processed_tabs += 1
            processed_rows += len(output_rows)

        typer.echo(
            "Run complete. "
            f"tabs={processed_tabs} "
            f"rows={processed_rows} "
            f"ok={counts.get('ok', 0)} "
            f"ambiguous={counts.get('ambiguous', 0)} "
            f"not_found={counts.get('not_found', 0)} "
            f"error={counts.get('error', 0)}"
        )
    except Exception as exc:  # noqa: BLE001
        typer.echo(f"Run failed [{exc.__class__.__name__}]: {exc}", err=True)
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
