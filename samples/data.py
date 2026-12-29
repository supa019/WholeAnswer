"""Shared fake records and the fields each kind of response can contain."""

from typing import NotRequired, TypedDict


class Record(TypedDict):
    id: int
    name: str


class Page(TypedDict):
    items: list[Record]


class CountedPage(Page):
    total: int


class ClearPage(CountedPage):
    truncated: bool
    warning: NotRequired[str]


class CamelPage(Page):
    totalCount: int


class BuriedPage(Page):
    metadata: dict[str, dict[str, int | str]]


RECORDS: list[Record] = [
    {"id": number, "name": f"Example {number}"} for number in range(1, 91)
]
