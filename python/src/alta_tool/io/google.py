from __future__ import annotations

from typing import Iterable

import gspread

from ..models import OutputRow, PlayerQuery
from .base import SheetJob

INPUT_TAB = "Input"
OUTPUT_TAB = "Output"
ROSTER_PREFIX = "Roster_"
RATINGS_PREFIX = "Ratings_"
REQUIRED_INPUT_HEADERS = ["first_name", "last_name"]


class GoogleSheetsClient:
    def __init__(self, service_account_json: str, sheet_id: str):
        self._gc = gspread.service_account(filename=service_account_json)
        self._sheet = self._gc.open_by_key(sheet_id)

    def list_input_jobs(self) -> list[SheetJob]:
        roster_jobs = [
            SheetJob(input_tab=ws.title, output_tab=_ratings_tab_name(ws.title))
            for ws in self._sheet.worksheets()
            if ws.title.startswith(ROSTER_PREFIX)
        ]
        if roster_jobs:
            return roster_jobs
        return [SheetJob(input_tab=INPUT_TAB, output_tab=OUTPUT_TAB)]

    def read_input(self, tab_name: str = INPUT_TAB) -> list[PlayerQuery]:
        try:
            ws = self._sheet.worksheet(tab_name)
        except gspread.exceptions.WorksheetNotFound as exc:
            raise ValueError(
                f"Missing required worksheet tab '{tab_name}'. "
                f"Create a tab named exactly '{tab_name}' with headers: "
                "first_name,last_name,city_hint,state_hint"
            ) from exc
        rows = ws.get_all_records(default_blank="")
        if not ws.row_values(1):
            raise ValueError(f"{tab_name} tab is missing header row")

        header = [h.strip() for h in ws.row_values(1)]
        missing = [h for h in REQUIRED_INPUT_HEADERS if h not in header]
        if missing:
            raise ValueError(f"{tab_name} tab missing required columns: {', '.join(missing)}")

        queries: list[PlayerQuery] = []
        for row in rows:
            first = (row.get("first_name") or "").strip()
            last = (row.get("last_name") or "").strip()
            if not first or not last:
                continue
            city = (row.get("city_hint") or "").strip() or None
            state = (row.get("state_hint") or "").strip().upper() or "GA"
            queries.append(
                PlayerQuery(
                    first_name=first,
                    last_name=last,
                    city_hint=city,
                    state_hint=state,
                )
            )
        return queries

    def write_output(self, rows: Iterable[OutputRow], tab_name: str = OUTPUT_TAB) -> None:
        try:
            ws = self._sheet.worksheet(tab_name)
        except gspread.exceptions.WorksheetNotFound:
            ws = self._sheet.add_worksheet(title=tab_name, rows=1000, cols=20)

        values = [OutputRow.headers()]
        values.extend(row.to_sheet_row() for row in rows)

        ws.clear()
        ws.update(values=values, range_name="A1")
        notes_col_idx = OutputRow.headers().index("notes")
        notes_col = chr(ord("A") + notes_col_idx)
        ws.format(f"{notes_col}:{notes_col}", {"wrapStrategy": "WRAP"})


def _ratings_tab_name(roster_tab_name: str) -> str:
    return f"{RATINGS_PREFIX}{roster_tab_name.removeprefix(ROSTER_PREFIX)}"
