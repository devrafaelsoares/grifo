"""INLABS XML -> Act. One <article> per XML file; the ZIPs also carry images."""

import hashlib
import io
import re
import zipfile
from datetime import datetime

from lxml import etree, html

from grifo.domain.act import Act

# The XML comes from outside: never resolve entities or touch the network.
_XML = etree.XMLParser(resolve_entities=False, no_network=True)
_BLOCKS = ("p", "tr", "br", "li", "div", "h1", "h2", "h3", "h4")


def parse_zip(content: bytes) -> list[Act]:
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        return [parse_article(zf.read(n)) for n in zf.namelist() if n.endswith(".xml")]


def parse_article(xml: bytes) -> Act:
    article = etree.fromstring(xml.removeprefix(b"\xef\xbb\xbf"), _XML).find("article")
    body = article.find("body")

    def field(tag: str) -> str:
        return (body.findtext(tag) or "").strip()

    organ = article.get("artCategory", "")
    body_html = field("Texto")
    return Act(
        inlabs_id=article.get("id", ""),
        materia_id=article.get("idMateria", ""),
        day=datetime.strptime(article.get("pubDate", ""), "%d/%m/%Y").date(),
        section=article.get("pubName", ""),
        organ=organ,
        root_organ=organ.split("/")[0],
        act_type=article.get("artType", ""),
        title=field("Identifica"),
        abstract=field("Ementa"),
        body=html_to_text(body_html),
        body_html=body_html,
        page=int(article.get("numberPage") or 0),
        url=article.get("pdfPage", ""),
        content_hash=hashlib.sha256(xml).hexdigest(),
    )


def html_to_text(fragment: str) -> str:
    """Paragraphs and table rows on their own lines, cells joined by ' | '."""
    if not fragment:
        return ""
    root = html.fragment_fromstring(fragment, create_parent="div")
    for el in root.iter("td", "th"):
        el.tail = " | " + (el.tail or "")
    for el in root.iter(*_BLOCKS):
        in_cell = el.tag != "tr" and any(a.tag in ("td", "th") for a in el.iterancestors())
        if not in_cell:
            el.tail = "\n" + (el.tail or "")
    lines = (re.sub(r"\s+", " ", line).strip(" |") for line in root.text_content().splitlines())
    return "\n".join(line for line in lines if line)
