"""Simulacao da tela do file browser do EverDrive-MD com a firmware de capas.

Tela de 320x224 (40x28 tiles de 8x8). A capa fica em PREVIEW_X=24, PREVIEW_Y=2
(tiles), 128x160, e o texto do Instagram na linha 1 a partir da coluna 2, como na
firmware POC135. A lista e as cores sao uma aproximacao do browser original.
"""

from __future__ import annotations

import os
from pathlib import Path

from PIL import Image

SCREEN_W, SCREEN_H = 320, 224
COVER_X, COVER_Y = 24 * 8, 2 * 8
TAG_COL, TAG_ROW = 2, 1
LIST_COL = 2
LIST_ROW = 3
LIST_ROWS = 23
NAME_CHARS = 21  # colunas 2..22; a capa comeca na coluna 24

# Cores no espaco do Mega Drive (3 bits por canal).
BG = (0, 0, 36)
TEXT = (216, 216, 216)
DIR_TEXT = (216, 216, 108)
SEL_BAR = (36, 72, 180)
SEL_TEXT = (252, 252, 252)
TAG = (108, 180, 252)
FOOT = (108, 108, 144)

# Fonte bitmap 8x8, ASCII 32..126 (8 bytes por caractere, bit 7 = pixel da esquerda).
_FONT = bytes.fromhex(
    "000000000000000030787830300030006c6c6c00000000006c6cfe6cfe6c6c00307cc0780cf8300000c6cc183066c600"
    "386c3876dccc76006060c000000000001830606060301800603018181830600000663cff3c660000003030fc30300000"
    "0000000000703060000000fc000000000000000000303000060c183060c0800078ccdcfceccc780030f030303030fc00"
    "78cc0c3860ccfc0078cc0c380ccc78001c3c6cccfe0c0c00fcc0f80c0ccc78003860c0f8cccc7800fccc0c1830606000"
    "78cccc78cccc780078cccc7c0c18700000003030003030000000303000703060183060c0603018000000fc00fc000000"
    "6030180c1830600078cc0c18300030007cc6dededec078003078ccccfccccc00fc66667c6666fc003c66c0c0c0663c00"
    "fc6c6666666cfc00fe6268786862fe00fe6268786860f0003c66c0c0ce663e00ccccccfccccccc007830303030307800"
    "1e0c0c0ccccc7800e6666c786c66e600f06060606266fe00c6eefed6c6c6c600c6e6f6decec6c600386cc6c6c66c3800"
    "fc66667c6060f00078ccccccdc781c00fc66667c786ce60078cce0381ccc7800fcb4303030307800ccccccccccccfc00"
    "cccccccccc783000c6c6c6d6feeec600c6c66c386cc6c600cccccc7830307800fecc983062c6fe007860606060607800"
    "c06030180c060200781818181818780010386cc60000000000000000000000ff30301800000000000000780c7ccc7600"
    "e0607c666666bc00000078ccc0cc78001c0c0c7ccccc7600000078ccfcc07800386c60f06060f000000076cccc7c0cf8"
    "e0606c766666e6003000703030307800180078181818d870e060666c786ce60070303030303078000000ecfed6c6c600"
    "0000f8cccccccc00000078cccccc78000000dc66667c60f0000076cccc7c0c1e0000d86c6c60f00000007cc0780cf800"
    "10307c30303418000000cccccccc76000000cccccc7830000000c6c6d6fe6c000000c66c386cc6000000cccccc7c0cf8"
    "0000fc983064fc001c3030e030301c001818180018181800e030301c3030e00076dc000000000000"
)


def _glyph(ch: str) -> bytes:
    code = ord(ch) if ch else 32
    if code < 32 or code > 126:
        code = ord("?")
    i = (code - 32) * 8
    return _FONT[i : i + 8]


def draw_text(img: Image.Image, col: int, row: int, text: str, color: tuple[int, int, int], max_chars: int | None = None) -> None:
    px = img.load()
    if max_chars is not None:
        text = text[:max_chars]
    for n, ch in enumerate(text):
        x0, y0 = (col + n) * 8, row * 8
        if x0 + 8 > img.width or y0 + 8 > img.height:
            break
        for y, bits in enumerate(_glyph(ch)):
            for x in range(8):
                if bits & (0x80 >> x):
                    px[x0 + x, y0 + y] = color


def folder_entries(folder: Path) -> list[tuple[str, bool]]:
    """Itens da pasta como o browser lista: pastas primeiro, depois arquivos, em ordem alfabetica."""
    dirs: list[str] = []
    files: list[str] = []
    try:
        with os.scandir(folder) as it:
            for e in it:
                if e.name.startswith("."):
                    continue
                try:
                    (dirs if e.is_dir() else files).append(e.name)
                except OSError:
                    continue
    except OSError:
        return []
    dirs.sort(key=str.upper)
    files.sort(key=str.upper)
    return [(d, True) for d in dirs] + [(f, False) for f in files]


def render_menu(entries: list[tuple[str, bool]], selected: int, cover: Image.Image | None, tag: str) -> Image.Image:
    img = Image.new("RGB", (SCREEN_W, SCREEN_H), BG)
    draw_text(img, TAG_COL, TAG_ROW, tag, TAG, 40 - TAG_COL)
    if entries:
        selected = max(0, min(selected, len(entries) - 1))
        page = selected // LIST_ROWS
        first = page * LIST_ROWS
        for i, (name, is_dir) in enumerate(entries[first : first + LIST_ROWS]):
            row = LIST_ROW + i
            label = ("/" + name) if is_dir else name
            if first + i == selected:
                img.paste(SEL_BAR, (0, row * 8, COVER_X - 4, row * 8 + 8))
                draw_text(img, LIST_COL - 1, row, ">", SEL_TEXT)
                draw_text(img, LIST_COL, row, label, SEL_TEXT, NAME_CHARS)
            else:
                draw_text(img, LIST_COL, row, label, DIR_TEXT if is_dir else TEXT, NAME_CHARS)
        pages = (len(entries) + LIST_ROWS - 1) // LIST_ROWS
        if pages > 1:
            draw_text(img, LIST_COL, LIST_ROW + LIST_ROWS + 1, f"{page + 1}/{pages}", FOOT)
    if cover is not None:
        if cover.size != (128, 160):
            cover = cover.resize((128, 160), Image.Resampling.NEAREST)
        img.paste(cover.convert("RGB"), (COVER_X, COVER_Y))
    return img
