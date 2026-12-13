"""Split an act into chunks small enough to embed, along the DOU's own structure."""

import re
from dataclasses import dataclass

from radar.domain.act import Act

# Lines where a DOU act changes subject: a new article, chapter, section, title or annex.
_STRUCTURE = re.compile(r"Art\. |(CAPÍTULO|Seção|SEÇÃO|TÍTULO|ANEXO)\b")


@dataclass(frozen=True)
class Chunk:
    ordinal: int
    text: str
    context: str  # what situates the chunk; embedded and indexed together with it


def metadata_header(act: Act) -> str:
    """The context every chunk gets for free, from the XML's own fields."""
    header = (
        f"{act.act_type} — {act.organ} — DOU {act.section} de {act.day:%d/%m/%Y}."
        f" {act.title.rstrip('.')}."
    )
    return f"{header} Ementa: {act.abstract}" if act.abstract else header


def split_act(act: Act, max_chars: int = 1500, overlap_chars: int = 300) -> list[Chunk]:
    """Pack whole lines (paragraphs, table rows) into chunks of at most max_chars.

    A chunk closes early, once half full, where a new article or annex begins. The next chunk
    repeats the previous chunk's last line when it is short, so a clause is not cut from its
    lead-in. 1500 chars (~400 tokens) plus the header fit the 512 tokens of e5 models.
    """
    header = metadata_header(act)
    lines = [piece for line in act.body.splitlines() for piece in _cut(line, max_chars)]
    groups: list[list[str]] = []
    current: list[str] = []
    for line in lines or [act.title]:
        size = sum(map(len, current)) + len(current)  # + newlines
        full = size + len(line) > max_chars
        new_part = size >= max_chars / 2 and _STRUCTURE.match(line)
        if current and (full or new_part):
            groups.append(current)
            tail = current[-1]
            fits = len(tail) <= overlap_chars and len(tail) + 1 + len(line) <= max_chars
            current = [tail] if fits else []
        current.append(line)
    if current:
        groups.append(current)
    return [Chunk(i, "\n".join(group), header) for i, group in enumerate(groups)]


def _cut(line: str, max_chars: int) -> list[str]:
    """A line longer than max_chars, cut between words (a lone giant word is cut anyway)."""
    pieces: list[str] = []
    piece = ""
    for word in line.split(" "):
        while len(word) > max_chars:
            pieces += [piece] if piece else []
            pieces.append(word[:max_chars])
            word, piece = word[max_chars:], ""
        if piece and len(piece) + 1 + len(word) > max_chars:
            pieces.append(piece)
            piece = word
        else:
            piece = f"{piece} {word}" if piece else word
    return [*pieces, piece] if piece else pieces
