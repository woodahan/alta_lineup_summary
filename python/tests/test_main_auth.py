import pytest

from alta_tool.io.base import SheetJob
from alta_tool.main import _validate_required_auth, run
from alta_tool.models import OutputRow, PlayerQuery


class FakeAdapter:
    def __init__(self, source_name: str, required_auth: bool, ok: bool):
        self.source_name = source_name
        self.required_auth = required_auth
        self._ok = ok
        self.loaded = False

    def load_cached_cookies(self):
        self.loaded = True

    def authenticate(self):
        return self._ok, "bad creds" if not self._ok else "ok"


def test_validate_required_auth_fails_fast() -> None:
    adapters = [FakeAdapter("t2", True, False)]
    with pytest.raises(RuntimeError):
        _validate_required_auth(adapters)  # type: ignore[arg-type]


def test_validate_required_auth_skips_optional_auth() -> None:
    adapters = [FakeAdapter("usta", False, False)]
    _validate_required_auth(adapters)  # type: ignore[arg-type]
    assert adapters[0].loaded is True


class FakeSheetBackend:
    def __init__(self) -> None:
        self.jobs = [
            SheetJob(input_tab="Roster_Empty", output_tab="Ratings_Empty"),
            SheetJob(input_tab="Roster_Women_A1", output_tab="Ratings_Women_A1"),
        ]
        self.inputs = {
            "Roster_Empty": [],
            "Roster_Women_A1": [PlayerQuery(first_name="Jane", last_name="Doe")],
        }
        self.writes: list[tuple[str, list[OutputRow]]] = []

    def list_input_jobs(self) -> list[SheetJob]:
        return self.jobs

    def read_input(self, tab_name: str = "Input") -> list[PlayerQuery]:
        return self.inputs[tab_name]

    def write_output(self, rows, tab_name: str = "Output") -> None:
        self.writes.append((tab_name, list(rows)))


def test_run_processes_each_roster_tab_and_skips_empty_without_stopping(monkeypatch, capsys) -> None:
    backend = FakeSheetBackend()
    processed: list[str] = []

    def fake_output_row(query: PlayerQuery, adapters) -> OutputRow:
        _ = adapters
        processed.append(query.full_name)
        return OutputRow(
            first_name=query.first_name,
            last_name=query.last_name,
            player_city=None,
            highest_rating_t2=None,
            highest_year_t2=None,
            profile_url_t2=None,
            highest_rating_ultimate=None,
            highest_year_ultimate=None,
            profile_url_ultimate=None,
            profile_url_usta=None,
            winning_rating=None,
            winning_play_year=None,
            winning_source=None,
            division_ranking=None,
            league_ranking=None,
            profile_url=None,
            match_confidence="low",
            status="not_found",
            notes="",
        )

    monkeypatch.setattr("alta_tool.main.load_settings", lambda: object())
    monkeypatch.setattr("alta_tool.main._build_adapters", lambda settings: [])
    monkeypatch.setattr("alta_tool.main._validate_required_auth", lambda adapters: None)
    monkeypatch.setattr("alta_tool.main.build_sheet_backend", lambda *args, **kwargs: backend)
    monkeypatch.setattr("alta_tool.main.process_player", fake_output_row)

    run(verbose=False)

    assert processed == ["Jane Doe"]
    assert [tab for tab, _rows in backend.writes] == ["Ratings_Empty", "Ratings_Women_A1"]
    assert backend.writes[0][1] == []
    assert len(backend.writes[1][1]) == 1
    assert "No valid input rows found in Roster_Empty sheet." in capsys.readouterr().out
