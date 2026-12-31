from typing import Protocol


class ClassificationCapability(Protocol):
    def classify(self, text: str) -> str: ...
