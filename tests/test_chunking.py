from dataclasses import replace
from datetime import date

from radar.domain.act import Act
from radar.domain.chunking import metadata_header, split_act

ACT = Act(
    inlabs_id="1",
    materia_id="m1",
    day=date(2026, 12, 11),
    section="DO1",
    organ="Ministério de Minas e Energia/Agência Nacional de Energia Elétrica",
    root_organ="Ministério de Minas e Energia",
    act_type="Resolução",
    title="RESOLUÇÃO NORMATIVA Nº 1.190, DE 8 DE DEZEMBRO DE 2026",
    abstract="Aprova o Submódulo 5.2 do PRORET.",
    body="RESOLUÇÃO NORMATIVA Nº 1.190\nAprova o Submódulo 5.2 do PRORET.",
    body_html="",
    page=148,
    url="http://example",
    content_hash="h",
)


def test_short_act_is_one_chunk_with_the_whole_body():
    chunks = split_act(ACT)

    assert [(c.ordinal, c.text) for c in chunks] == [(0, ACT.body)]


def test_header_names_type_organ_edition_date_title_and_abstract():
    header = metadata_header(ACT)

    assert header == (
        "Resolução — Ministério de Minas e Energia/Agência Nacional de Energia Elétrica"
        " — DOU DO1 de 11/12/2026. RESOLUÇÃO NORMATIVA Nº 1.190, DE 8 DE DEZEMBRO DE 2026."
        " Ementa: Aprova o Submódulo 5.2 do PRORET."
    )
    assert "Ementa" not in metadata_header(replace(ACT, abstract=""))


def test_every_chunk_carries_the_header_as_context():
    long_act = replace(ACT, body="\n".join(f"Parágrafo {i} " + "x" * 300 for i in range(20)))

    chunks = split_act(long_act, max_chars=1000)

    assert {c.context for c in chunks} == {metadata_header(long_act)}


def test_long_act_is_split_on_lines_without_losing_any():
    lines = [f"Parágrafo {i} " + "x" * 300 for i in range(20)]

    chunks = split_act(replace(ACT, body="\n".join(lines)), max_chars=1000, overlap_chars=0)

    assert all(len(c.text) <= 1000 for c in chunks)
    assert [line for c in chunks for line in c.text.splitlines()] == lines


def test_new_article_starts_a_new_chunk_once_the_current_one_is_half_full():
    body = "\n".join(["Considerando " + "x" * 550, "Art. 1º Fica aprovado " + "y" * 100])

    chunks = split_act(replace(ACT, body=body), max_chars=1000, overlap_chars=0)

    assert [c.text.splitlines()[0][:7] for c in chunks] == ["Conside", "Art. 1º"]


def test_next_chunk_repeats_the_last_short_line_as_overlap():
    lines = ["a" * 450, "b" * 450, "fim da cláusula", "c" * 900]

    chunks = split_act(replace(ACT, body="\n".join(lines)), max_chars=1000, overlap_chars=300)

    assert chunks[1].text.splitlines()[0] == "fim da cláusula"


def test_line_longer_than_the_limit_is_cut_between_words():
    body = " ".join(["palavra"] * 400)  # ~3200 chars in one line

    chunks = split_act(replace(ACT, body=body), max_chars=1000, overlap_chars=0)

    assert len(chunks) == 4
    assert all(len(c.text) <= 1000 for c in chunks)
    assert all(not c.text.startswith(" ") and "palavr " not in c.text for c in chunks)


def test_act_without_body_still_gets_a_chunk_with_its_title():
    chunks = split_act(replace(ACT, body=""))

    assert [c.text for c in chunks] == [ACT.title]
