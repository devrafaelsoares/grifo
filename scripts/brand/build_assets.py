"""Gera os arquivos da marca do Grifo em assets/brand/.

Uso: python3 scripts/brand/build_assets.py

Requer Inkscape (converte texto em curvas) e rsvg-convert (exporta PNG), além das fontes
Source Serif 4, IBM Plex Sans e IBM Plex Mono instaladas no sistema. Os SVG finais não
dependem de fonte nenhuma: todo texto vira contorno.
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "assets" / "brand"

# --------------------------------------------------------------------------- cores
C = {
    "papel-jornal": "#F3EFE6",
    "papel-jornal-claro": "#FAF8F3",
    "fio": "#D8D1C3",
    "tinta": "#16181C",
    "tinta-2": "#45484F",
    "tinta-3": "#686A71",
    "urucum": "#C4471B",
    "urucum-texto": "#A63615",
    "azulejo": "#1F3B5E",
    "noite": "#111317",
    "noite-2": "#1A1D22",
    "noite-fio": "#2D3138",
    "noite-texto": "#ECE6DA",
    "noite-texto-2": "#A9A59C",
    "urucum-noite": "#EF7A4A",
    "azulejo-noite": "#9DB7D6",
}

SERIF = "font-family:'Source Serif 4';font-weight:600;font-variation-settings:'opsz' 60"
MONO = "font-family:'IBM Plex Mono';font-weight:500"
SANS = "font-family:'IBM Plex Sans';font-weight:400"


# --------------------------------------------------------------------------- símbolo
def bars(x0: float, cx: float, cy: float, r: float, tops: list[float], h: float) -> list[str]:
    """Linhas de texto que formam o D: começam retas em x0 e terminam no arco de raio r
    centrado em (cx, cy). O bojo do D é meio disco de radar.
    """

    def xr(y: float) -> float:
        return cx + math.sqrt(max(r * r - (cy - y) ** 2, 0))

    return [
        f"M{x0:.2f} {t:.2f}H{xr(t):.2f}A{r} {r} 0 0 1 {xr(t + h):.2f} {t + h:.2f}H{x0:.2f}Z"
        for t in tops
    ]


def symbol_paths(ink: str, accent: str, small: bool = False) -> str:
    """Letra D de linhas: seis linhas (quatro no favicon), uma grifada em urucum."""
    if small:  # grade de 16, para favicon
        paths = bars(1.5, 7.5, 8, 7.5, [1, 5, 9, 13], 2)
        mark = 2
    else:  # grade de 64
        paths = bars(10, 30, 32, 24, [10, 18, 26, 34, 42, 50], 4)
        mark = 3
    return "".join(
        f'<path d="{d}" fill="{accent if i == mark else ink}"/>' for i, d in enumerate(paths)
    )


def svg(w: float, h: float, body: str, title: str = "Grifo") -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" role="img" aria-label="{title}">'
        f"<title>{title}</title>{body}</svg>"
    )


def wordmark(x: float, baseline: float, size: float, fill: str) -> str:
    return (
        f'<text x="{x}" y="{baseline}" style="{SERIF};font-size:{size}px;'
        f'letter-spacing:-0.01em" fill="{fill}">Grifo</text>'
    )


# --------------------------------------------------------------------------- peças
def lockup_h(ink: str, accent: str, bg: str | None = None) -> str:
    w, h = 204, 64
    rect = f'<rect width="{w}" height="{h}" fill="{bg}"/>' if bg else ""
    return svg(w, h, rect + symbol_paths(ink, accent) + wordmark(74, 54, 52, ink))


def lockup_v(ink: str, accent: str, bg: str | None = None) -> str:
    w, h = 160, 120
    rect = f'<rect width="{w}" height="{h}" fill="{bg}"/>' if bg else ""
    sym = f'<g transform="translate(48 0)">{symbol_paths(ink, accent)}</g>'
    txt = (
        f'<text x="80" y="114" text-anchor="middle" style="{SERIF};font-size:42px;'
        f'letter-spacing:-0.01em" fill="{ink}">Grifo</text>'
    )
    return svg(w, h, rect + sym + txt)


def symbol(ink: str, accent: str, bg: str | None = None) -> str:
    rect = f'<rect width="64" height="64" fill="{bg}"/>' if bg else ""
    return svg(64, 64, rect + symbol_paths(ink, accent))


def favicon() -> str:
    body = (
        f'<rect width="16" height="16" rx="2" fill="{C["tinta"]}"/>'
        f'<g transform="translate(1.5 1.5) scale(.8125)">'
        f"{symbol_paths(C['papel-jornal'], C['urucum-noite'], small=True)}</g>"
    )
    return svg(16, 16, body)


def app_icon() -> str:
    body = (
        f'<rect width="512" height="512" fill="{C["tinta"]}"/>'
        f'<g transform="translate(64 64) scale(6)">'
        f"{symbol_paths(C['papel-jornal'], C['urucum-noite'])}</g>"
    )
    return svg(512, 512, body)


def gazette_column(
    x: float,
    y: float,
    w: float,
    rows: int,
    hit: int,
    seed: int,
    rule: str = C["fio"],
    accent: str = C["urucum"],
) -> str:
    """Coluna de 'texto' abstrato, como uma página do diário vista de longe."""
    import random

    rnd = random.Random(seed)
    out = []
    for i in range(rows):
        yy = y + i * 22
        last = (i + 1) % 7 == 0
        ww = w * (rnd.uniform(0.35, 0.7) if last else rnd.uniform(0.93, 1))
        color = accent if i == hit else rule
        out.append(f'<rect x="{x}" y="{yy}" width="{ww:.1f}" height="8" fill="{color}"/>')
    return "".join(out)


def social_preview() -> str:
    w, h = 1280, 640
    p = [f'<rect width="{w}" height="{h}" fill="{C["papel-jornal"]}"/>']
    # fio superior duplo, como cabeçalho de jornal
    p.append(f'<rect x="80" y="72" width="1120" height="3" fill="{C["tinta"]}"/>')
    p.append(f'<rect x="80" y="80" width="1120" height="1" fill="{C["tinta"]}"/>')
    p.append(
        f'<text x="80" y="118" style="{MONO};font-size:20px" fill="{C["tinta-3"]}">'
        f"Diário Oficial da União · leitura diária · código aberto</text>"
    )
    # assinatura
    sym = symbol_paths(C["tinta"], C["urucum"])
    p.append(f'<g transform="translate(80 196) scale(1.5)">{sym}</g>')
    p.append(wordmark(212, 277, 84, C["tinta"]))
    p.append(
        f'<text style="{SANS};font-size:34px" fill="{C["tinta-2"]}">'
        f'<tspan x="80" y="380">Lê o Diário Oficial todo dia e avisa</tspan>'
        f'<tspan x="80" y="426">quando sai o ato que você procura.</tspan></text>'
    )
    # coluna do diário à direita
    p.append(f'<rect x="800" y="168" width="1" height="400" fill="{C["fio"]}"/>')
    p.append(gazette_column(840, 176, 360, 17, 11, 7))
    p.append(
        f'<text x="840" y="580" style="{MONO};font-size:18px" fill="{C["urucum-texto"]}">'
        f"seção 3 · licitações de software</text>"
    )
    p.append(f'<rect x="80" y="566" width="660" height="1" fill="{C["fio"]}"/>')
    p.append(
        f'<text x="80" y="600" style="{MONO};font-size:20px" fill="{C["tinta-3"]}">'
        f"github.com/devrafaelsoares/grifo</text>"
    )
    return svg(w, h, "".join(p), "Grifo — prévia social")


def project_thumb() -> str:
    """Miniatura 1024 x 571: só a assinatura sobre fundo noite, para cards pequenos."""
    w, h, s = 1024, 571, 2.4
    x, y = (w - 204 * s) / 2, (h - 64 * s) / 2
    sym = symbol_paths(C["noite-texto"], C["urucum-noite"])
    body = (
        f'<rect width="{w}" height="{h}" fill="{C["noite"]}"/>'
        f'<g transform="translate({x:.1f} {y:.1f}) scale({s})">'
        f"{sym}{wordmark(74, 54, 52, C['noite-texto'])}</g>"
    )
    return svg(w, h, body, "Grifo")


def project_card() -> str:
    """Capa 1024 x 571 em fundo noite, para portfólio e listas de projetos."""
    w, h = 1024, 571
    p = [f'<rect width="{w}" height="{h}" fill="{C["noite"]}"/>']
    p.append(f'<rect x="64" y="56" width="896" height="3" fill="{C["noite-texto"]}"/>')
    p.append(f'<rect x="64" y="64" width="896" height="1" fill="{C["noite-texto"]}"/>')
    p.append(
        f'<text x="64" y="100" style="{MONO};font-size:17px" fill="{C["noite-texto-2"]}">'
        f"Diário Oficial da União · código aberto</text>"
    )
    sym = symbol_paths(C["noite-texto"], C["urucum-noite"])
    p.append(f'<g transform="translate(64 170) scale(1.375)">{sym}</g>')
    p.append(wordmark(176, 244, 78, C["noite-texto"]))
    p.append(
        f'<text style="{SANS};font-size:27px" fill="{C["noite-texto-2"]}">'
        f'<tspan x="64" y="340">Lê o Diário Oficial todo dia e</tspan>'
        f'<tspan x="64" y="378">avisa quando sai o ato que</tspan>'
        f'<tspan x="64" y="416">você procura.</tspan></text>'
    )
    p.append(f'<rect x="616" y="150" width="1" height="360" fill="{C["noite-fio"]}"/>')
    p.append(gazette_column(652, 158, 308, 15, 9, 7, C["noite-fio"], C["urucum-noite"]))
    p.append(
        f'<text x="652" y="510" style="{MONO};font-size:15px" fill="{C["urucum-noite"]}">'
        f"seção 3 · licitações de software</text>"
    )
    return svg(w, h, "".join(p), "Grifo — capa do projeto")


# --------------------------------------------------------------------------- saída
def outline(src: str, dest: Path) -> None:
    """Converte texto em curvas com o Inkscape e grava SVG puro."""
    with tempfile.NamedTemporaryFile("w", suffix=".svg", delete=False) as f:
        f.write(src)
        tmp = f.name
    subprocess.run(
        [
            "inkscape",
            tmp,
            "--export-text-to-path",
            "--export-plain-svg",
            f"--export-filename={dest}",
        ],
        check=True,
        capture_output=True,
    )
    Path(tmp).unlink()


def png(src: Path, dest: Path, width: int) -> None:
    subprocess.run(["rsvg-convert", "-w", str(width), "-o", str(dest), str(src)], check=True)


def main() -> None:
    for tool in ("inkscape", "rsvg-convert"):
        if not shutil.which(tool):
            raise SystemExit(f"falta {tool} no PATH")
    OUT.mkdir(parents=True, exist_ok=True)
    pieces = {
        "grifo-horizontal.svg": lockup_h(C["tinta"], C["urucum"]),
        "grifo-horizontal-negativo.svg": lockup_h(C["noite-texto"], C["urucum-noite"]),
        "grifo-horizontal-mono.svg": lockup_h(C["tinta"], C["tinta"]),
        "grifo-vertical.svg": lockup_v(C["tinta"], C["urucum"]),
        "grifo-vertical-negativo.svg": lockup_v(C["noite-texto"], C["urucum-noite"]),
        "grifo-simbolo.svg": symbol(C["tinta"], C["urucum"]),
        "grifo-simbolo-negativo.svg": symbol(C["noite-texto"], C["urucum-noite"]),
        "grifo-simbolo-mono.svg": symbol(C["tinta"], C["tinta"]),
        "favicon.svg": favicon(),
        "app-icon.svg": app_icon(),
        "social-preview.svg": social_preview(),
        "project-card.svg": project_card(),
        "project-thumb.svg": project_thumb(),
    }
    for name, src in pieces.items():
        outline(src, OUT / name)

    png(OUT / "social-preview.svg", OUT / "social-preview.png", 1280)
    png(OUT / "app-icon.svg", OUT / "app-icon-512.png", 512)
    png(OUT / "app-icon.svg", OUT / "apple-touch-icon.png", 180)
    for s in (16, 32, 48):
        png(OUT / "favicon.svg", OUT / f"favicon-{s}.png", s)
    subprocess.run(
        [
            "magick",
            *(str(OUT / f"favicon-{s}.png") for s in (16, 32, 48)),
            str(OUT / "favicon.ico"),
        ],
        check=True,
    )
    for s in (16, 32, 48):
        (OUT / f"favicon-{s}.png").unlink()
    png(OUT / "grifo-horizontal.svg", OUT / "grifo-horizontal.png", 1020)
    png(OUT / "grifo-horizontal-negativo.svg", OUT / "grifo-horizontal-negativo.png", 1020)

    (OUT / "tokens.json").write_text(json.dumps({"color": C}, indent=2, ensure_ascii=False) + "\n")
    print("\n".join(sorted(p.name for p in OUT.iterdir())))


if __name__ == "__main__":
    main()
