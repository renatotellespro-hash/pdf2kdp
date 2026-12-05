"""Small text helpers shared by extraction, structure, and the EPUB writer."""

from __future__ import annotations

import re

_CONTROL = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F]")


def clean_text(value: str | None) -> str:
    """Collapse whitespace and drop characters XML cannot store."""

    if not value:
        return ""
    text = value.replace("\u00a0", " ").replace("\u200b", "")
    text = _CONTROL.sub("", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def is_portuguese(language: str) -> bool:
    return language.lower().split("-", 1)[0] == "pt"
