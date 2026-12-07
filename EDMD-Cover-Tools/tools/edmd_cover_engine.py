"""Motor da EDMD Cover Tools: biblioteca de jogos, associacao de capas,
cache de conversao, leitura dos .PAK do cartao e geracao dos .PAK.

A conversao de imagem e a montagem do pack continuam nos modulos originais
(scimg_tool, edmd_bulk_convert_covers_h160, edmd_build_cover_pack_paged_h160),
para que os .PAK gerados sejam identicos aos da ferramenta anterior.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import struct
import tempfile
import threading
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from PIL import Image

import scimg_tool
from edmd_build_cover_pack import ENTRY_SIZE, ENTRY_STRUCT, NAME_SIZE, SECTOR_SIZE, align, cover_key
from edmd_build_cover_pack_paged_h160 import FIRST_SECTOR_ENTRIES, NEXT_SECTOR_ENTRIES, build_paged_pack, inspect_paged_pack
from edmd_build_cover_pack_paged_h160 import HEADER_STRUCT as PACK_HEADER
from edmd_build_cover_pack_paged_h160 import MAGIC as PACK_MAGIC
from edmd_build_cover_pack_paged_h160 import VERSION as PACK_VERSION
from edmd_bulk_convert_covers_h160 import (
    IMAGE_EXTS,
    INDEX_SECTORS,
    build_lookup,
    choose_rom_matches,
    convert_one,
    crop_for_image,
    iter_roms,
    load_crop_map,
    normalize_key,
    pack_letter_for_name,
    resolve_from_lookup,
    title_key,
)

ENGINE_VERSION = "h160-v1"
PACK_LIMIT = INDEX_SECTORS * 10  # 15 setores de indice = 150 capas por pack
COVER_W = 128
COVER_H = 160
PACK_LETTERS = ["0"] + [chr(c) for c in range(ord("A"), ord("Z") + 1)]
NO_COVER = "-"
MAP_FILE_NAME = "cover-map.csv"
CROP_FILE_NAME = "cover-crops.json"

Crop = tuple[float, float, float, float]


def app_data_dir() -> Path:
    override = os.environ.get("EDMD_COVER_TOOLS_HOME")
    if override:
        path = Path(override)
        path.mkdir(parents=True, exist_ok=True)
        return path
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())
    path = Path(base) / "EDMD-Cover-Tools"
    path.mkdir(parents=True, exist_ok=True)
    return path


# ---------------------------------------------------------------------------
# Modelo


@dataclass
class Game:
    rom: Path
    rel: str
    stem: str
    letter: str
    key: str
    cover: Path | None = None
    source: str = ""  # "auto", "manual", "none" (sem capa por escolha) ou ""
    sd_pak: Path | None = None
    sd_offset: int = 0
    sd_size: int = 0
    from_sd: bool = False  # sem capa na pasta: mantem a capa que ja esta no cartao

    @property
    def has_cover(self) -> bool:
        return self.cover is not None

    @property
    def will_have_cover(self) -> bool:
        """Tera capa no console depois de gerar (da pasta ou mantida do cartao)."""
        return self.cover is not None or self.from_sd

    @property
    def on_sd(self) -> bool:
        return self.sd_pak is not None

    @property
    def supported(self) -> bool:
        return self.letter in PACK_LETTERS


@dataclass
class Library:
    rom_root: Path | None = None
    cover_dir: Path | None = None
    games: list[Game] = field(default_factory=list)
    images: list[Path] = field(default_factory=list)
    used_images: set[Path] = field(default_factory=set)
    crops: dict[str, Crop] = field(default_factory=dict)
    manual: dict[str, str] = field(default_factory=dict)  # rom rel (upper) -> valor da capa ou NO_COVER
    map_errors: list[str] = field(default_factory=list)
    sd_keys: dict[str, tuple[Path, int, int]] = field(default_factory=dict)
    keep_sd: bool = True  # jogos sem capa na pasta mantem a capa do cartao

    def pack_counts(self) -> dict[str, int]:
        counts = {letter: 0 for letter in PACK_LETTERS}
        seen: dict[str, set[str]] = defaultdict(set)
        for g in self.games:
            if g.will_have_cover and g.supported and g.key not in seen[g.letter]:
                seen[g.letter].add(g.key)
                counts[g.letter] += 1
        return counts

    def unmatched_images(self) -> list[Path]:
        return [p for p in self.images if p not in self.used_images]


# ---------------------------------------------------------------------------
# Varredura


def scan_images(cover_dir: Path | None) -> list[Path]:
    if cover_dir is None or not cover_dir.is_dir():
        return []
    return sorted(
        [p for p in cover_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS],
        key=lambda p: p.name.upper(),
    )


def rom_key(stem: str) -> str:
    return cover_key(Path(stem + ".SCIMG")).rstrip(b"\0").decode("ascii")


def scan_roms(rom_root: Path | None) -> list[Game]:
    if rom_root is None or not rom_root.is_dir():
        return []
    games = []
    for rom in iter_roms(rom_root):
        try:
            rel = rom.relative_to(rom_root).as_posix()
        except ValueError:
            rel = rom.name
        games.append(Game(rom=rom, rel=rel, stem=rom.stem, letter=pack_letter_for_name(rom.stem), key=rom_key(rom.stem)))
    return games


def read_sd_packs(pak_dir: Path | None) -> dict[str, tuple[Path, int, int]]:
    """Le o catalogo de todos os X.PAK da pasta. Retorna chave -> (pak, offset, tamanho)."""
    result: dict[str, tuple[Path, int, int]] = {}
    if pak_dir is None or not pak_dir.is_dir():
        return result
    for letter in PACK_LETTERS:
        pak = pak_dir / f"{letter}.PAK"
        if not pak.is_file():
            continue
        try:
            info = inspect_paged_pack(pak)
        except Exception:
            continue
        for entry in info["entries"]:
            result[str(entry["key"]).upper()] = (pak, int(entry["offset"]), int(entry["size"]))
    return result


# ---------------------------------------------------------------------------
# Mapa manual (CSV compativel com a ferramenta anterior: colunas cover,rom)


def read_manual_map(path: Path | None) -> dict[str, str]:
    result: dict[str, str] = {}
    if path is None or not path.is_file():
        return result
    text = path.read_text(encoding="utf-8-sig")
    try:
        dialect = csv.Sniffer().sniff(text[:2048], delimiters=",;")
    except csv.Error:
        dialect = csv.excel
    for row in csv.DictReader(text.splitlines(), dialect=dialect):
        lower = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
        cover = lower.get("cover") or lower.get("image") or lower.get("capa") or ""
        rom = lower.get("rom") or lower.get("game") or lower.get("jogo") or ""
        if rom and cover:
            result[rom.replace("\\", "/")] = cover
    return result


def write_manual_map(path: Path, manual: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = ["cover,rom"]
    for rom, cover in sorted(manual.items(), key=lambda kv: kv[0].upper()):
        rows.append(_csv_line(cover, rom))
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")


def _csv_line(*values: str) -> str:
    out = []
    for v in values:
        if any(ch in v for ch in ',";\n'):
            v = '"' + v.replace('"', '""') + '"'
        out.append(v)
    return ",".join(out)


def cover_value_for(path: Path, cover_dir: Path | None) -> str:
    if cover_dir is not None:
        try:
            return path.relative_to(cover_dir).as_posix()
        except ValueError:
            pass
    return str(path)


# ---------------------------------------------------------------------------
# Recortes


def read_crops(path: Path | None) -> dict[str, Crop]:
    if path is None:
        return {}
    try:
        return load_crop_map(path)
    except (OSError, ValueError, json.JSONDecodeError):
        return {}


def save_crop(path: Path, image: Path, crop: Crop | None) -> None:
    raw: dict = {}
    if path.is_file():
        try:
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            raw = {}
    crops = raw.get("crops") if isinstance(raw.get("crops"), dict) else {}
    # remove chaves antigas da mesma imagem (o leitor ignora maiusculas)
    for key in [k for k in crops if k.upper() in (image.name.upper(), image.stem.upper())]:
        crops.pop(key, None)
    if crop is not None:
        crops[image.name] = [round(float(v), 6) for v in crop]
    payload = {"version": 1, "target": "128x160", "crops": crops}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def auto_crop(width: int, height: int) -> Crop:
    target = COVER_W / COVER_H
    ratio = width / height
    if ratio > target:
        crop_w = height * target
        left = (width - crop_w) / 2
        return (left / width, 0.0, (left + crop_w) / width, 1.0)
    crop_h = width / target
    top = (height - crop_h) / 2
    return (0.0, top / height, 1.0, (top + crop_h) / height)


# ---------------------------------------------------------------------------
# Associacao


def build_library(
    rom_root: Path | None,
    cover_dir: Path | None,
    pak_dir: Path | None,
    map_path: Path | None,
    crop_path: Path | None,
    relative_names: bool = True,
    match_variants: bool = True,
    keep_sd: bool = True,
) -> Library:
    lib = Library(rom_root=rom_root, cover_dir=cover_dir, keep_sd=keep_sd)
    lib.games = scan_roms(rom_root)
    lib.images = scan_images(cover_dir)
    lib.crops = read_crops(crop_path)
    lib.sd_keys = read_sd_packs(pak_dir)
    try:
        lib.manual = {k.upper(): v for k, v in read_manual_map(map_path).items()}
    except (OSError, UnicodeDecodeError) as exc:
        lib.manual = {}
        lib.map_errors.append(str(exc))
    rematch(lib, relative_names, match_variants)
    return lib


def rematch(lib: Library, relative_names: bool = True, match_variants: bool = True) -> None:
    roms = [g.rom for g in lib.games]
    by_rom = {g.rom: g for g in lib.games}
    by_stem_exact: dict[str, list[Path]] = defaultdict(list)
    by_exact: dict[str, list[Path]] = defaultdict(list)
    by_title: dict[str, list[Path]] = defaultdict(list)
    for rom in roms:
        by_stem_exact[rom.stem.upper()].append(rom)
        by_exact[normalize_key(rom.stem)].append(rom)
        by_title[title_key(rom.stem)].append(rom)

    for g in lib.games:
        g.cover = None
        g.source = ""
        sd = lib.sd_keys.get(g.key)
        g.sd_pak, g.sd_offset, g.sd_size = (sd if sd else (None, 0, 0))

    # Mesma ordem da ferramenta anterior: imagens em ordem alfabetica, a ultima ganha.
    for image in lib.images:
        for rom in choose_rom_matches(image.stem, by_stem_exact, by_exact, by_title, match_variants and relative_names, not relative_names):
            g = by_rom.get(rom)
            if g is not None:
                g.cover = image
                g.source = "auto"

    # Associacoes manuais sempre ganham.
    if lib.manual:
        image_lookup = build_lookup(list(lib.images), lib.cover_dir)
        for g in lib.games:
            value = lib.manual.get(g.rel.upper())
            if value is None:
                continue
            if value == NO_COVER:
                g.cover = None
                g.source = "none"
                continue
            resolved = resolve_from_lookup(value, lib.cover_dir or Path("."), image_lookup) if lib.cover_dir else (Path(value) if Path(value).is_file() else None)
            if resolved is None and Path(value).is_file():
                resolved = Path(value)
            if resolved is None:
                lib.map_errors.append(f"{g.rel}: {value}")
                continue
            g.cover = resolved
            g.source = "manual"

    lib.used_images = {g.cover for g in lib.games if g.cover is not None}
    for g in lib.games:
        g.from_sd = lib.keep_sd and g.cover is None and g.on_sd and g.source != "none"


def set_manual(lib: Library, game: Game, cover: Path | None, map_path: Path) -> None:
    """cover=None marca o jogo como 'sem capa'."""
    lib.manual[game.rel.upper()] = NO_COVER if cover is None else cover_value_for(cover, lib.cover_dir)
    _save_manual(lib, map_path)


def clear_manual(lib: Library, game: Game, map_path: Path) -> None:
    lib.manual.pop(game.rel.upper(), None)
    _save_manual(lib, map_path)


def _save_manual(lib: Library, map_path: Path) -> None:
    by_upper = {g.rel.upper(): g.rel for g in lib.games}
    write_manual_map(map_path, {by_upper.get(k, k): v for k, v in lib.manual.items()})


def suggest_covers(lib: Library, game: Game, limit: int = 60) -> list[Path]:
    """Capas parecidas com o nome do jogo, melhores primeiro."""
    target = title_key(game.stem)
    words = [w for w in _words(game.stem) if len(w) > 1]
    scored = []
    for image in lib.images:
        tk = title_key(image.stem)
        if tk == target:
            score = 1000
        elif target and (tk.startswith(target) or target.startswith(tk)):
            score = 500
        else:
            iw = set(_words(image.stem))
            score = sum(10 for w in words if w in iw)
        if score > 0:
            scored.append((-score, image.name.upper(), image))
    scored.sort()
    return [s[2] for s in scored[:limit]]


def _words(text: str) -> list[str]:
    import re

    text = re.sub(r"\([^)]*\)", " ", text)
    return [w for w in re.split(r"[^a-z0-9]+", text.lower()) if w]


# ---------------------------------------------------------------------------
# SCIMG em memoria


def decode_scimg(data: bytes) -> Image.Image:
    header = scimg_tool.HEADER_STRUCT
    magic, _version, width, height, pal_count, flags, tile_base, tile_count, _r, pal_off, tile_off, map_off, _crc = header.unpack(data[: header.size])
    if magic != scimg_tool.MAGIC:
        raise ValueError("not a SCIMG file")
    pal = struct.unpack(">" + "H" * pal_count, data[pal_off : pal_off + pal_count * 2])
    rgb = [scimg_tool.rgb_from_genesis(w) for w in pal] + [(0, 0, 0)] * 16
    tiles = data[tile_off : tile_off + tile_count * 32]
    if flags & scimg_tool.FLAG_LINEAR_TILES:
        tilemap = list(range(width * height))
    else:
        raw = struct.unpack(">" + "H" * (width * height), data[map_off : map_off + width * height * 2])
        tilemap = [(v & 0x07FF) - tile_base for v in raw]
    w_px, h_px = width * 8, height * 8
    pixels = bytearray(w_px * h_px)
    for t, idx in enumerate(tilemap):
        if idx < 0 or idx >= tile_count:
            continue
        tx, ty = t % width, t // width
        tile = tiles[idx * 32 : idx * 32 + 32]
        for y in range(8):
            row = (ty * 8 + y) * w_px + tx * 8
            for i in range(4):
                b = tile[y * 4 + i]
                pixels[row + i * 2] = b >> 4
                pixels[row + i * 2 + 1] = b & 0x0F
    img = Image.frombytes("P", (w_px, h_px), bytes(pixels))
    flat: list[int] = []
    for c in rgb[:16]:
        flat.extend(c)
    img.putpalette(flat)
    return img.convert("RGB")


def read_sd_scimg(game: Game) -> bytes:
    if game.sd_pak is None:
        raise FileNotFoundError(game.rel)
    with open(game.sd_pak, "rb") as fh:
        fh.seek(game.sd_offset)
        data = fh.read(game.sd_size)
    if len(data) != game.sd_size or data[:4] != scimg_tool.MAGIC:
        raise ValueError(f"{game.sd_pak.name}: capa invalida para {game.key}")
    return data


def read_sd_cover(game: Game) -> Image.Image | None:
    if game.sd_pak is None:
        return None
    try:
        return decode_scimg(read_sd_scimg(game))
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Conversao com cache


class ConvertCache:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or (app_data_dir() / "cache")
        self.root.mkdir(parents=True, exist_ok=True)
        # A lista (miniaturas) e a previa podem pedir a mesma capa ao mesmo tempo:
        # uma conversao por capa de cada vez, as outras esperam e leem o resultado.
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    def _lock_for(self, key: str) -> threading.Lock:
        with self._locks_guard:
            lock = self._locks.get(key)
            if lock is None:
                lock = self._locks[key] = threading.Lock()
            return lock

    def _key(self, image: Path, crop: Crop | None) -> str:
        st = image.stat()
        raw = f"{ENGINE_VERSION}|{image.resolve()}|{st.st_size}|{st.st_mtime_ns}|{crop}"
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()

    def scimg(self, image: Path, crop: Crop | None) -> bytes:
        key = self._key(image, crop)
        path = self.root / (key + ".scimg")
        with self._lock_for(key):
            if path.is_file():
                data = path.read_bytes()
                if len(data) > 0x200:
                    return data
            with tempfile.TemporaryDirectory(prefix="edmd-") as tmp:
                dst = Path(tmp) / "cover.SCIMG"
                convert_one(image, dst, Path(tmp), crop)
                data = dst.read_bytes()
            tmp_path = path.with_name(f"{key}.{os.getpid()}.{threading.get_ident()}.part")
            try:
                tmp_path.write_bytes(data)
                os.replace(tmp_path, path)
            except OSError:
                # Outro programa (outra janela aberta) gravou ao mesmo tempo: a capa convertida vale igual.
                tmp_path.unlink(missing_ok=True)
            return data

    def preview(self, image: Path, crop: Crop | None) -> Image.Image:
        return decode_scimg(self.scimg(image, crop))

    def clear(self) -> int:
        n = 0
        for p in self.root.glob("*.scimg"):
            p.unlink(missing_ok=True)
            n += 1
        return n


def crop_for(lib: Library, image: Path) -> Crop | None:
    return crop_for_image(image, lib.cover_dir or image.parent, lib.crops)


# ---------------------------------------------------------------------------
# Geracao dos .PAK


@dataclass
class PackPlan:
    letters: dict[str, list[Game]]
    over_limit: dict[str, int]
    unsupported: list[Game]
    duplicates: list[tuple[Game, Game]]


def plan_packs(lib: Library) -> PackPlan:
    letters: dict[str, list[Game]] = defaultdict(list)
    unsupported: list[Game] = []
    duplicates: list[tuple[Game, Game]] = []
    keys: dict[tuple[str, str], Game] = {}
    for g in sorted(lib.games, key=lambda g: g.stem.upper()):
        if not g.will_have_cover:
            continue
        if not g.supported:
            unsupported.append(g)
            continue
        prev = keys.get((g.letter, g.key))
        if prev is not None:
            duplicates.append((prev, g))
            continue
        keys[(g.letter, g.key)] = g
        letters[g.letter].append(g)
    over = {k: len(v) for k, v in letters.items() if len(v) > PACK_LIMIT}
    return PackPlan(dict(sorted(letters.items())), over, unsupported, duplicates)


def stale_letters(plan: PackPlan, out_dir: Path) -> list[str]:
    return [letter for letter in PACK_LETTERS if letter not in plan.letters and (out_dir / f"{letter}.PAK").is_file()]


def lost_from_sd(lib: Library) -> list[Game]:
    """Jogos que tem capa no cartao hoje e ficariam sem capa ao gerar."""
    return [g for g in lib.games if g.on_sd and not g.will_have_cover and g.supported]


Progress = Callable[[str, int, int], None]
Log = Callable[[str], None]


def generate_packs(
    lib: Library,
    out_dir: Path,
    report_root: Path,
    cache: ConvertCache,
    backup: bool = True,
    progress: Progress | None = None,
    log: Log | None = None,
    stop: Callable[[], bool] | None = None,
) -> dict:
    progress = progress or (lambda *_a: None)
    log = log or (lambda _t: None)
    plan = plan_packs(lib)
    if plan.over_limit:
        raise ValueError("over_limit:" + ",".join(f"{k}={v}" for k, v in plan.over_limit.items()))

    run_dir = report_root / datetime.now().strftime("run-%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs = [g for games in plan.letters.values() for g in games]
    failures: list[dict[str, str]] = []
    blobs: dict[str, bytes] = {}
    progress("convert", 0, len(jobs))
    for i, g in enumerate(jobs, start=1):
        if stop and stop():
            raise InterruptedError()
        # Capas mantidas do cartao sao lidas aqui, antes de qualquer .PAK ser regravado.
        name = g.cover.name if g.cover is not None else f"{g.sd_pak.name if g.sd_pak else '?'}:{g.key}"
        try:
            if g.cover is not None:
                blobs[g.rel] = cache.scimg(g.cover, crop_for(lib, g.cover))
            else:
                blobs[g.rel] = read_sd_scimg(g)
        except Exception as exc:  # noqa: BLE001 - o relatorio continua
            failures.append({"image": name, "rom": g.rel, "error": str(exc)})
            log(f"ERRO {name}: {exc}")
        progress("convert", i, len(jobs))

    backup_dir = None
    packs = []
    # Packs que ja existem no destino mas nao tem mais nenhuma capa: regravados vazios,
    # para o console nao mostrar capas antigas.
    letters = dict(plan.letters)
    for letter in stale_letters(plan, out_dir):
        letters[letter] = []
    letters = dict(sorted(letters.items()))
    progress("pack", 0, len(letters))
    with tempfile.TemporaryDirectory(prefix="edmd-pack-") as tmp:
        for i, (letter, games) in enumerate(letters.items(), start=1):
            letter_dir = Path(tmp) / letter
            letter_dir.mkdir()
            for g in games:
                blob = blobs.get(g.rel)
                if blob is not None:
                    (letter_dir / f"{g.stem}.SCIMG").write_bytes(blob)
            target = out_dir / f"{letter}.PAK"
            if backup and target.is_file():
                if backup_dir is None:
                    backup_dir = run_dir / "backup-pak"
                    backup_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, backup_dir / target.name)
            staged = Path(tmp) / f"{letter}.PAK"
            result = build_paged_pack(letter_dir, staged, index_sectors_override=INDEX_SECTORS)
            shutil.copyfile(staged, target)
            packs.append({"letter": letter, "count": result["count"], "output": str(target), "size_bytes": result["size_bytes"], "skipped": result["skipped"]})
            log(f"{letter}.PAK  {result['count']}")
            progress("pack", i, len(letters))

    unmatched_roms = [g.rel for g in lib.games if not g.will_have_cover]
    unmatched_images = [p.name for p in lib.unmatched_images()]
    report = {
        "tool": "EDMD Cover Tools",
        "engine": ENGINE_VERSION,
        "rom_root": str(lib.rom_root),
        "input_dir": str(lib.cover_dir),
        "output_dir": str(out_dir),
        "image_count": len(lib.images),
        "rom_count": len(lib.games),
        "matched_count": len(jobs) - len(failures),
        "kept_from_sd_count": sum(1 for g in jobs if g.cover is None),
        "unmatched_image_count": len(unmatched_images),
        "unmatched_rom_count": len(unmatched_roms),
        "failure_count": len(failures),
        "backup_dir": str(backup_dir) if backup_dir else None,
        "packs": packs,
        "unsupported_roms": [g.rel for g in plan.unsupported],
        "duplicate_keys": [{"kept": a.rel, "ignored": b.rel} for a, b in plan.duplicates],
        "unmatched_images": unmatched_images,
        "unmatched_roms": unmatched_roms,
        "failures": failures,
        "matched": [{"image": g.cover.name if g.cover else "", "rom": g.rel, "letter": g.letter, "source": g.source if g.cover else "sd"} for g in jobs],
    }
    (run_dir / "conversion-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    (run_dir / "unmatched-images.txt").write_text("".join(n + "\n" for n in unmatched_images), encoding="utf-8")
    (run_dir / "unmatched-roms.txt").write_text("".join(n + "\n" for n in unmatched_roms), encoding="utf-8")
    report["run_dir"] = str(run_dir)
    return report


def delete_packs(out_dir: Path, report_root: Path, backup: bool = True) -> dict:
    """Apaga 0.PAK e A.PAK a Z.PAK de `out_dir` (com copia na pasta de relatorio, se `backup`)."""
    paks = [out_dir / f"{letter}.PAK" for letter in PACK_LETTERS if (out_dir / f"{letter}.PAK").is_file()]
    backup_dir = None
    if backup and paks:
        backup_dir = report_root / datetime.now().strftime("delete-%Y%m%d-%H%M%S") / "backup-pak"
        backup_dir.mkdir(parents=True, exist_ok=True)
        for pak in paks:
            shutil.copy2(pak, backup_dir / pak.name)
    deleted = []
    for pak in paks:
        pak.unlink()
        deleted.append(pak.name)
    return {"deleted": deleted, "backup_dir": str(backup_dir) if backup_dir else None}


# ---------------------------------------------------------------------------
# Atualizacao incremental: inclui, troca ou tira capas de um .PAK sem refazer
# o pack inteiro. A capa nova vai para o fim do arquivo e so o indice (os 15
# primeiros setores) e regravado. Os outros .PAK nem sao abertos para escrita.


@dataclass
class PackEntry:
    key: str
    offset: int
    size: int
    crc: int


def _entry_pos(idx: int) -> int:
    if idx < FIRST_SECTOR_ENTRIES:
        return PACK_HEADER.size + idx * ENTRY_SIZE
    rel = idx - FIRST_SECTOR_ENTRIES
    return (1 + rel // NEXT_SECTOR_ENTRIES) * SECTOR_SIZE + (rel % NEXT_SECTOR_ENTRIES) * ENTRY_SIZE


def read_pack_index(path: Path) -> list[PackEntry] | None:
    """Indice de um X.PAK no formato que esta ferramenta grava; None se nao existe ou e outro formato."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(INDEX_SECTORS * SECTOR_SIZE)
            file_size = os.fstat(fh.fileno()).st_size
    except OSError:
        return None
    if len(head) < INDEX_SECTORS * SECTOR_SIZE:
        return None
    magic, _ver, _res, count, entry_size, index_size, sector_size = PACK_HEADER.unpack_from(head, 0)
    if magic != PACK_MAGIC or entry_size != ENTRY_SIZE or index_size != INDEX_SECTORS * SECTOR_SIZE or sector_size != SECTOR_SIZE or count > PACK_LIMIT:
        return None
    entries = []
    for idx in range(count):
        raw, offset, size, crc, _r = ENTRY_STRUCT.unpack_from(head, _entry_pos(idx))
        if offset < index_size or offset + size > file_size:
            return None
        entries.append(PackEntry(raw.split(b"\0", 1)[0].decode("ascii", "replace").upper(), offset, size, crc))
    return entries


def _key_bytes(key: str) -> bytes:
    raw = key.upper().encode("ascii", "ignore")[: NAME_SIZE - 1]
    return raw + bytes(NAME_SIZE - len(raw))


def update_pack_in_place(path: Path, put: dict[str, bytes], remove: set[str] = frozenset(), fresh: bool = False) -> dict:
    """Inclui/troca as capas de `put` e tira as chaves de `remove`.

    Os dados novos sao gravados no fim do arquivo antes do indice: se a gravacao
    for interrompida, o pack continua valido com o indice antigo. `fresh` comeca
    um pack vazio (pack inexistente ou em outro formato).
    """
    index_size = INDEX_SECTORS * SECTOR_SIZE
    entries = None if fresh else read_pack_index(path)
    if entries is None:
        if path.exists() and not fresh:
            raise ValueError(f"{path.name}: formato desconhecido")
        entries = []
        fresh = True
    by_key = {e.key: e for e in entries}
    remove = {k.upper() for k in remove}
    for k in remove:
        by_key.pop(k, None)
    added, replaced = [], []
    new_keys = [k for k in put if k.upper() not in remove]
    for k in new_keys:
        (replaced if k.upper() in by_key else added).append(k.upper())
    if len(by_key) + len(added) > PACK_LIMIT:
        raise ValueError(f"{path.name}: mais de {PACK_LIMIT} capas")

    mode = "wb" if fresh else "r+b"
    with open(path, mode) as fh:
        if fresh:
            fh.write(bytes(index_size))
        end = align(fh.seek(0, os.SEEK_END))
        fh.seek(end)
        for k in new_keys:
            data = put[k]
            if data[:4] != scimg_tool.MAGIC:
                raise ValueError(f"{k}: SCIMG invalido")
            by_key[k.upper()] = PackEntry(k.upper(), end, len(data), zlib.crc32(data) & 0xFFFFFFFF)
            padded = data + bytes(align(len(data)) - len(data))
            fh.write(padded)
            end += len(padded)
        fh.flush()
        os.fsync(fh.fileno())
        # Mesma ordem do montador original (nome do arquivo .SCIMG).
        ordered = sorted(by_key.values(), key=lambda e: e.key + ".SCIMG")
        index = bytearray(index_size)
        PACK_HEADER.pack_into(index, 0, PACK_MAGIC, PACK_VERSION, 0, len(ordered), ENTRY_SIZE, index_size, SECTOR_SIZE)
        for idx, e in enumerate(ordered):
            ENTRY_STRUCT.pack_into(index, _entry_pos(idx), _key_bytes(e.key), e.offset, e.size, e.crc, 0)
        fh.seek(0)
        fh.write(index)
        fh.flush()
        os.fsync(fh.fileno())
        size = fh.seek(0, os.SEEK_END)
    used = sum(align(e.size) for e in ordered)
    return {"count": len(ordered), "added": added, "replaced": replaced, "removed": sorted(remove & {e.key for e in entries}),
            "size_bytes": size, "unused_bytes": max(0, size - index_size - used), "fresh": fresh}


@dataclass
class PackChange:
    letter: str
    path: Path
    put: dict[str, bytes] = field(default_factory=dict)
    added: list[str] = field(default_factory=list)
    replaced: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    fresh: bool = False  # pack novo (ou em outro formato): comeca vazio

    @property
    def empty(self) -> bool:
        return not (self.put or self.removed or self.fresh)


def _game_changes(lib: Library, games: list[Game], out_dir: Path, cache: ConvertCache, plan_letters: dict[str, list[Game]] | None,
                  progress: Progress, log: Log, stop: Callable[[], bool] | None, failures: list[dict[str, str]]) -> dict[str, PackChange]:
    """Compara as capas de `games` com o que esta nos .PAK de `out_dir`.

    Com `plan_letters` (atualizacao completa), chaves que estao no pack e nao
    estao no plano sao tiradas, como aconteceria refazendo o pack.
    """
    changes: dict[str, PackChange] = {}
    indexes: dict[str, list[PackEntry] | None] = {}

    def change_for(letter: str) -> PackChange:
        if letter not in changes:
            path = out_dir / f"{letter}.PAK"
            idx = read_pack_index(path)
            indexes[letter] = idx
            changes[letter] = PackChange(letter, path, fresh=idx is None)
        return changes[letter]

    progress("convert", 0, len(games))
    for i, g in enumerate(games, start=1):
        if stop and stop():
            raise InterruptedError()
        ch = change_for(g.letter)
        current = {e.key: e for e in indexes[g.letter] or []}
        if g.cover is not None:
            try:
                data = cache.scimg(g.cover, crop_for(lib, g.cover))
            except Exception as exc:  # noqa: BLE001
                failures.append({"image": g.cover.name, "rom": g.rel, "error": str(exc)})
                log(f"ERRO {g.cover.name}: {exc}")
                progress("convert", i, len(games))
                continue
            old = current.get(g.key)
            if old is None:
                ch.put[g.key] = data
                ch.added.append(g.key)
            elif old.size != len(data) or old.crc != zlib.crc32(data) & 0xFFFFFFFF:
                ch.put[g.key] = data
                ch.replaced.append(g.key)
        elif g.from_sd and ch.fresh:
            # O pack de destino nao tem essa capa: copia do pack lido no cartao.
            try:
                ch.put[g.key] = read_sd_scimg(g)
                ch.added.append(g.key)
            except Exception as exc:  # noqa: BLE001
                failures.append({"image": f"{g.letter}.PAK:{g.key}", "rom": g.rel, "error": str(exc)})
        progress("convert", i, len(games))

    if plan_letters is not None:
        for letter in PACK_LETTERS:
            path = out_dir / f"{letter}.PAK"
            if letter not in changes and not path.is_file():
                continue
            ch = change_for(letter)
            wanted = {g.key for g in plan_letters.get(letter, [])}
            ch.removed = sorted(e.key for e in indexes[letter] or [] if e.key not in wanted)
            if ch.fresh and not wanted and not path.is_file():
                ch.fresh = False
    return {k: v for k, v in sorted(changes.items()) if not v.empty}


def prepare_update(lib: Library, out_dir: Path, cache: ConvertCache, progress: Progress | None = None,
                   log: Log | None = None, stop: Callable[[], bool] | None = None) -> tuple[list[PackChange], list[dict[str, str]]]:
    """O que muda em cada .PAK para o cartao ficar como o plano. Nao grava nada."""
    plan = plan_packs(lib)
    if plan.over_limit:
        raise ValueError("over_limit:" + ",".join(f"{k}={v}" for k, v in plan.over_limit.items()))
    failures: list[dict[str, str]] = []
    games = [g for v in plan.letters.values() for g in v]
    changes = _game_changes(lib, games, out_dir, cache, plan.letters, progress or (lambda *_a: None), log or (lambda _t: None), stop, failures)
    return list(changes.values()), failures


def prepare_games(lib: Library, games: list[Game], out_dir: Path, cache: ConvertCache) -> tuple[list[PackChange], list[dict[str, str]]]:
    """So estes jogos: grava a capa nova ou tira a capa de quem ficou sem capa."""
    failures: list[dict[str, str]] = []
    with_cover = [g for g in games if g.supported and g.cover is not None]
    changes = _game_changes(lib, with_cover, out_dir, cache, None, lambda *_a: None, lambda _t: None, None, failures)
    for g in games:
        if g.supported and not g.will_have_cover:
            idx = read_pack_index(out_dir / f"{g.letter}.PAK") or []
            if any(e.key == g.key for e in idx):
                ch = changes.setdefault(g.letter, PackChange(g.letter, out_dir / f"{g.letter}.PAK"))
                ch.removed.append(g.key)
    counts = Counter()
    for ch in changes.values():
        idx = read_pack_index(ch.path) or []
        counts[ch.letter] = len({e.key for e in idx} | set(ch.added)) - len(ch.removed)
    over = [f"{k}={v}" for k, v in counts.items() if v > PACK_LIMIT]
    if over:
        raise ValueError("over_limit:" + ",".join(over))
    return [changes[k] for k in sorted(changes)], failures


def apply_update(changes: list[PackChange], report_root: Path, backup: bool = True,
                 progress: Progress | None = None, log: Log | None = None) -> dict:
    progress = progress or (lambda *_a: None)
    log = log or (lambda _t: None)
    run_dir = report_root / datetime.now().strftime("run-%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    backup_dir = None
    packs = []
    progress("pack", 0, len(changes))
    for i, ch in enumerate(changes, start=1):
        if backup and ch.path.is_file():
            if backup_dir is None:
                backup_dir = run_dir / "backup-pak"
                backup_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ch.path, backup_dir / ch.path.name)
        ch.path.parent.mkdir(parents=True, exist_ok=True)
        result = update_pack_in_place(ch.path, ch.put, set(ch.removed), ch.fresh)
        result.update({"letter": ch.letter, "output": str(ch.path)})
        packs.append(result)
        log(f"{ch.letter}.PAK  +{len(result['added'])}  ~{len(result['replaced'])}  -{len(result['removed'])}  ({result['count']})")
        progress("pack", i, len(changes))
    report = {
        "tool": "EDMD Cover Tools",
        "engine": ENGINE_VERSION,
        "mode": "update",
        "backup_dir": str(backup_dir) if backup_dir else None,
        "packs": packs,
        "added_count": sum(len(p["added"]) for p in packs),
        "replaced_count": sum(len(p["replaced"]) for p in packs),
        "removed_count": sum(len(p["removed"]) for p in packs),
        "unused_bytes": sum(p["unused_bytes"] for p in packs),
    }
    (run_dir / "update-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    report["run_dir"] = str(run_dir)
    return report


__all__ = [
    "COVER_H",
    "COVER_W",
    "CROP_FILE_NAME",
    "ConvertCache",
    "Game",
    "Library",
    "MAP_FILE_NAME",
    "NAME_SIZE",
    "PACK_LETTERS",
    "PACK_LIMIT",
    "auto_crop",
    "build_library",
    "clear_manual",
    "crop_for",
    "decode_scimg",
    "delete_packs",
    "apply_update",
    "generate_packs",
    "prepare_games",
    "prepare_update",
    "read_pack_index",
    "update_pack_in_place",
    "plan_packs",
    "read_sd_cover",
    "read_sd_scimg",
    "rematch",
    "save_crop",
    "set_manual",
    "suggest_covers",
]
