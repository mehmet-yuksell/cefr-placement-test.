"""How an item is presented to a test-taker (no answer key ever leaves this module).

Options are shown in a per-session random order (the same shuffle the
Streamlit app used) and identified by opaque ids derived from the session
seed, so neither the order nor the ids reveal which option is the key, and an
id from one session is meaningless in another.
"""

from __future__ import annotations

import hashlib
import random
import re
from dataclasses import dataclass
from typing import Literal

from placement.errors import InvalidAnswerError
from placement.models import UNSURE, Item, Passage

UNSURE_OPTION_ID = "unsure"
_STEM_TOKEN_RE = re.compile(r"\[([^\[\]]+)\]|_{3,}")

StemKind = Literal["text", "segment", "gap"]


@dataclass(frozen=True)
class StemPart:
    kind: StemKind
    text: str


@dataclass(frozen=True)
class OptionView:
    id: str
    text: str


@dataclass(frozen=True)
class PassageView:
    id: str
    title: str
    paragraphs: tuple[str, ...]


def option_id(seed: int, item_id: str, text: str) -> str:
    """Opaque, session-bound id of one option."""
    return hashlib.sha256(f"{seed}:{item_id}:{text}".encode()).hexdigest()[:12]


def shuffled_options(item: Item, seed: int) -> tuple[OptionView, ...]:
    """The item's options in this session's order (unchanged from the original app)."""
    options = list(item.options)
    random.Random(f"{seed}:{item.id}").shuffle(options)
    return tuple(OptionView(option_id(seed, item.id, text), text) for text in options)


def resolve_option(item: Item, seed: int, chosen_id: str) -> str:
    """Option text (or ``UNSURE``) for an option id; raise InvalidAnswerError if unknown."""
    if chosen_id == UNSURE_OPTION_ID:
        return UNSURE
    for option in shuffled_options(item, seed):
        if option.id == chosen_id:
            return option.text
    raise InvalidAnswerError(f"option {chosen_id!r} does not belong to item {item.id}")


def stored_option_id(item: Item, seed: int, chosen: str) -> str:
    """Option id of a stored answer (the inverse of :func:`resolve_option`)."""
    return UNSURE_OPTION_ID if chosen == UNSURE else option_id(seed, item.id, chosen)


def stem_parts(question: str) -> tuple[StemPart, ...]:
    """Split a stem into plain text, ``[segments]`` (error identification) and ``___`` gaps."""
    parts: list[StemPart] = []
    cursor = 0
    for match in _STEM_TOKEN_RE.finditer(question):
        if match.start() > cursor:
            parts.append(StemPart("text", question[cursor : match.start()]))
        if match.group(1) is not None:
            parts.append(StemPart("segment", match.group(1)))
        else:
            parts.append(StemPart("gap", ""))
        cursor = match.end()
    if cursor < len(question):
        parts.append(StemPart("text", question[cursor:]))
    return tuple(parts)


def passage_view(passage: Passage) -> PassageView:
    paragraphs = tuple(line.strip() for line in passage.text.split("\n") if line.strip())
    return PassageView(passage.id, passage.title, paragraphs)
