from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Act:
    """One act published in the DOU, as INLABS delivers it."""

    inlabs_id: str
    materia_id: str
    day: date
    section: str  # pubName: DO1, DO2E... kept as text so an unknown edition never breaks parsing
    organ: str  # full hierarchy, e.g. "Ministério X/Secretaria Y"
    root_organ: str
    act_type: str
    title: str
    abstract: str  # the "ementa"; empty for most personnel acts
    body: str  # plain text, one paragraph or table row per line
    body_html: str
    page: int
    url: str
    content_hash: str
