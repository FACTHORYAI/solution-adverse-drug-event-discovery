"""One model answer per text: validate it against the schema and turn it into mention rows."""

from __future__ import annotations

import json
import re
import unicodedata

ASSERTION_KINDS = (
    "experienced",
    "experienced_drug_unsure",
    "unclear_if_happened",
    "feared_or_asked",
    "conditional",
    "denied",
)

# soft hyphen, zero-width space and joiners, word joiner, byte order mark: removed
_ZERO_WIDTH = re.compile("[\xad\u200b-\u200d\u2060\ufeff]")
# every dash is a hyphen, and these are the characters Unicode calls white space
_DASHES = str.maketrans(dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2015\u2212", "-"))
_SPACE = re.compile("[\t\n\x0b\x0c\r \x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+")


def normalise(name: str) -> str:
    """A drug or event name as every query compares it: no zero-width characters, NFC, every dash
    a hyphen, every run of white space one space, trimmed, lower-cased."""
    text = unicodedata.normalize("NFC", _ZERO_WIDTH.sub("", name)).translate(_DASHES)
    # one character at a time, as DuckDB lowers: no context rules, one character for one
    return "".join(c.lower()[0] for c in _SPACE.sub(" ", text).strip(" "))


def parse_extraction(answer: str) -> dict:
    """Parse a model answer and hold it to text/extraction.schema.json.

    Raises ValueError with the reason; the whole text is then rejected, never half of it.
    """
    try:
        document = json.loads(answer)
    except json.JSONDecodeError as error:
        message = f"model answer is not JSON: {error.msg} at position {error.pos}"
        raise ValueError(message) from error
    _check_keys(document, {"drugs", "events"}, "the answer")
    for drug in _items(document, "drugs"):
        _check_keys(drug, {"name"}, "a drug")
        _check_name(drug["name"], "a drug's name")
    for event in _items(document, "events"):
        _check_keys(event, {"name", "assertion", "drugs"}, "an event")
        _check_name(event["name"], "an event's name")
        if event["assertion"] not in ASSERTION_KINDS:
            message = f"assertion is not one of {', '.join(ASSERTION_KINDS)}"
            raise ValueError(message)
        for name in _items(event, "drugs"):
            _check_name(name, "a drug of an event")
    return document


def mention_rows(text_id: str, text: str, document: dict) -> tuple[list[dict], list[dict]]:
    """The drug_mentions and event_mentions rows of one validated answer.

    The model names things; the places are found here, in code points (start included, end
    excluded), and are null where the name is not in the text as written.
    """
    names = [drug["name"] for drug in document["drugs"]]
    names += [name for event in document["events"] for name in event["drugs"]]
    drugs: dict[str, str] = {}
    for name in names:
        drugs.setdefault(normalise(name), name)

    drug_rows = []
    for name in drugs.values():
        for start, end in _places(name, text) or [(None, None)]:
            drug_rows.append(
                {"text_id": text_id, "drug": name, "start_offset": start, "end_offset": end}
            )

    event_rows = []
    seen: dict[str, int] = {}
    for event in document["events"]:
        # the second mention of an event takes its second place in the text, and so on
        key = normalise(event["name"])
        places = _places(event["name"], text)
        index = seen.get(key, 0)
        seen[key] = index + 1
        start, end = places[min(index, len(places) - 1)] if places else (None, None)
        tied = list({normalise(name): drugs[normalise(name)] for name in event["drugs"]}.values())
        for drug in tied or [None]:
            event_rows.append(
                {
                    "text_id": text_id,
                    "event": event["name"],
                    "assertion": event["assertion"],
                    "drug": drug,
                    "start_offset": start,
                    "end_offset": end,
                }
            )
    return drug_rows, event_rows


def _places(name: str, text: str) -> list[tuple[int, int]]:
    """Where the text names this, as whole words, whatever the letter case."""
    pattern = rf"(?<!\w){re.escape(name.strip())}(?!\w)"
    return [match.span() for match in re.finditer(pattern, text, re.IGNORECASE)]


def _check_keys(item: object, keys: set[str], what: str) -> None:
    if not isinstance(item, dict):
        message = f"{what} is not a JSON object"
        raise ValueError(message)
    if set(item) != keys:
        message = f"{what} has the keys {sorted(item)}, not {sorted(keys)}"
        raise ValueError(message)


def _items(item: dict, key: str) -> list:
    if not isinstance(item[key], list):
        message = f"{key} is not a JSON array"
        raise ValueError(message)
    return item[key]


def _check_name(name: object, what: str) -> None:
    if not isinstance(name, str) or not name.strip():
        message = f"{what} is not a non-empty string"
        raise ValueError(message)
