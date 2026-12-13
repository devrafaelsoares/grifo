import io
import zipfile
from datetime import date
from pathlib import Path

from radar.adapters.inlabs.parser import parse_article, parse_zip

FIXTURES = Path(__file__).parent / "fixtures" / "inlabs"


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def test_parses_metadata_of_a_real_act():
    act = parse_article(fixture("aneel_resolution.xml"))

    assert act.inlabs_id == "52614840"
    assert act.materia_id == "24744077"
    assert act.day == date(2026, 12, 11)
    assert act.section == "DO1"
    assert (
        act.organ
        == "Ministério de Minas e Energia/Agência Nacional de Energia Elétrica/Diretoria Colegiada"
    )
    assert act.root_organ == "Ministério de Minas e Energia"
    assert act.act_type == "Resolução"
    assert act.title == "RESOLUÇÃO NORMATIVA DA ANEEL Nº 1.190, DE 8 DE DEZEMBRO DE 2026"
    assert act.abstract.startswith("Aprova a versão 2.0 do Submódulo 5.2")
    assert act.page == 148
    assert act.url.endswith("data=11/12/2026&jornal=515&pagina=148")


def test_body_keeps_one_paragraph_per_line():
    lines = parse_article(fixture("aneel_resolution.xml")).body.splitlines()

    assert lines[0] == "RESOLUÇÃO NORMATIVA DA ANEEL Nº 1.190, DE 8 DE DEZEMBRO DE 2026"
    assert lines[1].startswith("Aprova a versão 2.0")


def test_act_without_abstract_has_empty_abstract():
    act = parse_article(fixture("dispatch_without_abstract.xml"))

    assert act.abstract == ""
    assert act.section == "DO2E"


def test_table_rows_become_lines_with_separated_cells():
    lines = parse_article(fixture("table.xml")).body.splitlines()

    assert "Processo Sei nº | CNPJ | Empresa" in lines


def test_parse_zip_reads_every_xml_and_skips_images():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("a.xml", fixture("aneel_resolution.xml"))
        zf.writestr("b.xml", fixture("table.xml"))
        zf.writestr("photo.jpg", b"\xff\xd8 not xml")

    acts = parse_zip(buffer.getvalue())

    assert sorted(a.act_type for a in acts) == ["Despacho", "Resolução"]


def test_content_hash_changes_with_the_content():
    xml = fixture("dispatch_without_abstract.xml")

    assert parse_article(xml).content_hash == parse_article(xml).content_hash
    assert (
        parse_article(xml).content_hash
        != parse_article(xml.replace(b"SIAPE", b"Siape")).content_hash
    )
