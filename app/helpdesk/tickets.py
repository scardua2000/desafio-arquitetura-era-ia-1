from datetime import date
from typing import Protocol


class TicketSource(Protocol):
    def in_period(self, start: date, end: date) -> list[dict]: ...
