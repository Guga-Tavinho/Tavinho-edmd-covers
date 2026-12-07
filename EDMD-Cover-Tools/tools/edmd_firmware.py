"""Firmware de capas: acha a versao mais recente de cada idioma nas releases do
repositorio no GitHub, baixa e copia o .BIN para a raiz do cartao SD.

A instalacao de verdade e feita no proprio EverDrive (menu OS Update); aqui so
copiamos o arquivo. A firmware original (pasta EDMD) nunca e tocada.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

from edmd_online import USER_AGENT, OnlineError, safe_file_name

REPO = "Guga-Tavinho/Tavinho-edmd-covers"
RELEASES_URL = f"https://github.com/{REPO}/releases"
API_URL = f"https://api.github.com/repos/{REPO}/releases?per_page=100"
TIMEOUT = 25
MAX_SIZE = 4 * 1024 * 1024  # a OS do EverDrive-MD V2 tem 64 KiB; folga para versoes futuras

FIRMWARE_LANGS = ("pt", "en", "es")
_LANG_TOKENS = {"pt": {"PTBR", "PT", "BR"}, "en": {"EN", "ENG"}, "es": {"ES", "ESP"}}


@dataclass
class Firmware:
    lang: str
    tag: str
    title: str
    file: str  # "COVERS-PTBR.BIN"
    size: int
    url: str
    date: str  # ISO 8601 (data do arquivo na release)

    @property
    def day(self) -> str:
        return self.date[:10]


def firmware_lang(file_name: str) -> str | None:
    """Idioma pelo nome do arquivo: COVERS-PTBR.BIN -> pt, COVERS-EN.BIN -> en..."""
    if not file_name.upper().endswith(".BIN"):
        return None
    tokens = set(re.split(r"[^A-Z0-9]+", Path(file_name).stem.upper()))
    for lang, names in _LANG_TOKENS.items():
        if tokens & names:
            return lang
    return None


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read()


def _from_github() -> dict[str, Firmware]:
    try:
        releases = json.loads(_get(API_URL))
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429):
            raise OnlineError("online_rate") from exc
        raise OnlineError("online_net", str(exc)) from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise OnlineError("online_net", str(exc)) from exc
    latest: dict[str, Firmware] = {}
    for rel in releases:
        if rel.get("draft") or rel.get("prerelease"):
            continue
        for asset in rel.get("assets", []):
            lang = firmware_lang(asset.get("name", ""))
            if lang is None:
                continue
            fw = Firmware(
                lang=lang,
                tag=rel.get("tag_name", ""),
                title=(rel.get("name") or rel.get("tag_name") or "").strip(),
                file=asset["name"],
                size=int(asset.get("size") or 0),
                url=asset["browser_download_url"],
                date=asset.get("updated_at") or rel.get("published_at") or "",
            )
            if lang not in latest or fw.date > latest[lang].date:
                latest[lang] = fw
    if not latest:
        raise OnlineError("fw_none", RELEASES_URL)
    return latest


def fetch_firmwares(cache_dir: Path) -> tuple[dict[str, Firmware], str]:
    """Firmware mais recente de cada idioma. Retorna (por idioma, origem: "github" ou "cache")."""
    cache_file = cache_dir / "firmware.json"
    try:
        found = _from_github()
    except OnlineError as exc:
        try:
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            return {lang: Firmware(**fw) for lang, fw in data.items()}, "cache"
        except (OSError, ValueError, TypeError):
            raise exc from None
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps({k: asdict(v) for k, v in found.items()}, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    return found, "github"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _cache_target(fw: Firmware, cache_dir: Path) -> Path:
    return cache_dir / "firmware" / safe_file_name(fw.tag or "latest") / safe_file_name(fw.file)


def cached_path(fw: Firmware, cache_dir: Path) -> Path | None:
    """O .BIN desta versao, se ja foi baixado."""
    target = _cache_target(fw, cache_dir)
    return target if target.is_file() and target.stat().st_size == fw.size else None


def download(fw: Firmware, cache_dir: Path, progress: Callable[[int, int], None] | None = None) -> Path:
    """Baixa o .BIN para o cache local (pasta por release) e confere o tamanho."""
    cached = cached_path(fw, cache_dir)
    if cached is not None:
        return cached
    target = _cache_target(fw, cache_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    try:
        req = urllib.request.Request(fw.url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp, open(part, "wb") as fh:
            total = int(resp.headers.get("Content-Length") or fw.size or 0)
            done = 0
            while True:
                chunk = resp.read(16384)
                if not chunk:
                    break
                done += len(chunk)
                if done > MAX_SIZE:
                    raise OnlineError("fw_bad", fw.file)
                fh.write(chunk)
                if progress:
                    progress(done, total)
    except urllib.error.HTTPError as exc:
        part.unlink(missing_ok=True)
        if exc.code in (403, 429):
            raise OnlineError("online_rate") from exc
        raise OnlineError("online_net", f"{fw.file}: {exc}") from exc
    except (urllib.error.URLError, OSError) as exc:
        part.unlink(missing_ok=True)
        raise OnlineError("online_net", f"{fw.file}: {exc}") from exc
    except OnlineError:
        part.unlink(missing_ok=True)
        raise
    size = part.stat().st_size
    if size == 0 or (fw.size and size != fw.size):
        part.unlink(missing_ok=True)
        raise OnlineError("fw_bad", fw.file)
    part.replace(target)
    return target


def card_status(fw: Firmware, local: Path | None, sd_root: Path) -> str:
    """"missing" (nao esta no cartao), "same" (igual ao da release), "different",
    ou "present" (ha um arquivo com o mesmo nome, mas a versao ainda nao foi baixada para comparar)."""
    dest = sd_root / safe_file_name(fw.file)
    if not dest.is_file():
        return "missing"
    if local is not None and local.is_file():
        return "same" if sha256(dest) == sha256(local) else "different"
    return "present"


def install(local: Path, sd_root: Path, name: str) -> dict:
    """Copia o .BIN para a raiz do cartao (arquivo temporario + troca) e confere byte a byte."""
    if not sd_root.is_dir():
        raise OSError(f"{sd_root}")
    dest = sd_root / safe_file_name(name)
    want = sha256(local)
    replaced = dest.is_file()
    if replaced and sha256(dest) == want:
        return {"path": dest, "sha256": want, "status": "same"}
    tmp = dest.with_name(dest.name + ".tmp")
    try:
        with open(local, "rb") as src, open(tmp, "wb") as out:
            out.write(src.read())
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)
    if sha256(dest) != want:
        raise OSError(f"{dest}: SHA-256")
    return {"path": dest, "sha256": want, "status": "replaced" if replaced else "new"}


__all__ = ["FIRMWARE_LANGS", "Firmware", "RELEASES_URL", "cached_path", "card_status", "download", "fetch_firmwares", "firmware_lang", "install", "sha256"]
