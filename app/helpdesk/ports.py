from collections.abc import Iterator
from typing import Protocol


class ClassificationCapability(Protocol):
    def classify(self, text: str) -> str: ...


class ExtractionCapability(Protocol):
    def extract(self, text: str) -> str: ...


class SuggestionCapability(Protocol):
    def suggest(self, text: str) -> Iterator[str]: ...


class TopicsCapability(Protocol):
    def topics(self, text: str) -> str: ...
