from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Protocol

from ..models import OutputRow, PlayerQuery


@dataclass(frozen=True)
class SheetJob:
    input_tab: str
    output_tab: str


class SheetBackend(Protocol):
    def list_input_jobs(self) -> list[SheetJob]:
        ...

    def read_input(self, tab_name: str = "Input") -> list[PlayerQuery]:
        ...

    def write_output(self, rows: Iterable[OutputRow], tab_name: str = "Output") -> None:
        ...
