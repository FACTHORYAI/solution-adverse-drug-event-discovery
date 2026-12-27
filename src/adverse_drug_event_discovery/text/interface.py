"""The one interface every text task is written against."""

from typing import Protocol


class TextModel(Protocol):
    """Anything that reads one text and answers as the instructions ask implements this."""

    def complete(self, instructions: str, text: str) -> str:
        """Return the model's answer for one text."""
        ...
