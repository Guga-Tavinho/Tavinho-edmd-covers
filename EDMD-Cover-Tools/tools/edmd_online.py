"""Capas online: lista as imagens da pasta covers-pack do repositorio do projeto
no GitHub, acha a capa de cada jogo pelo nome e baixa.

A lista vem da API do GitHub; se o GitHub recusar (limite de 60 consultas por
hora sem login), usa o espelho do jsDelivr; sem internet, usa a ultima lista
salva neste computador. As imagens baixadas ficam num cache local e sao
copiadas para a pasta de capas do usuario quando ele escolhe usar.
"""

from __future__ import annotations

import json
import re
import shutil
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PIL import Image

from edmd_bulk_convert_covers_h160 import IMAGE_EXTS, normalize_key, title_key

REPO = "Guga-Tavinho/Tavinho-edmd-covers"
BRANCH = "main"
FOLDER = "covers-pack"
PAGE_URL = f"https://github.com/{REPO}/tree/{BRANCH}/{FOLDER}"
RAW_BASE = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/{FOLDER}/"
MEDIA_BASE = f"https://media.githubusercontent.com/media/{REPO}/{BRANCH}/{FOLDER}/"
USER_AGENT = "EDMD-Cover-Tools"
TIMEOUT = 25


class OnlineError(Exception):
    """Erro com codigo de texto (traduzido pela interface)."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass
class OnlineCover:
    name: str  # "Addams Family, The (USA).png"
    size: int

    @property
    def title(self) -> str:
        return Path(self.name).stem

    @property
    def url(self) -> str:
        return RAW_BASE + urllib.parse.quote(self.name)

    @property
    def key(self) -> str:
        return normalize_key(self.title)

    @property
    def tkey(self) -> str:
        return title_key(self.title)

    @property
    def search(self) -> str:
        return " " + " ".join(re.findall(r"[a-z0-9]+", self.title.lower().replace("_", "'"))) + " "


def _get(url: str, accept: str | None = None) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    if accept:
        req.add_header("Accept", accept)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read()


def _from_github() -> list[OnlineCover]:
    api = f"https://api.github.com/repos/{REPO}"
    try:
        # A API de conteudo para em 1000 arquivos: pega a arvore da pasta, sem limite.
        root = json.loads(_get(f"{api}/contents?ref={BRANCH}", "application/vnd.github+json"))
        sha = next((e["sha"] for e in root if e.get("type") == "dir" and e.get("name") == FOLDER), None)
        if sha is None:
            raise OnlineError("online_not_found", PAGE_URL)
        tree = json.loads(_get(f"{api}/git/trees/{sha}", "application/vnd.github+json"))
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429):
            raise OnlineError("online_rate") from exc
        if exc.code == 404:
            raise OnlineError("online_not_found", PAGE_URL) from exc
        raise OnlineError("online_net", str(exc)) from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise OnlineError("online_net", str(exc)) from exc
    return [OnlineCover(e["path"], int(e.get("size") or 0)) for e in tree.get("tree", []) if e.get("type") == "blob" and "/" not in e["path"]]


def _from_jsdelivr() -> list[OnlineCover]:
    data = json.loads(_get(f"https://data.jsdelivr.com/v1/packages/gh/{REPO}@{BRANCH}?structure=flat"))
    prefix = f"/{FOLDER}/"
    covers = []
    for e in data.get("files", []):
        path = e.get("name", "")
        if path.startswith(prefix) and "/" not in path[len(prefix):]:
            covers.append(OnlineCover(path[len(prefix):], int(e.get("size") or 0)))
    if not covers:
        raise OnlineError("online_net", "jsDelivr")
    return covers


def fetch_catalog(cache_dir: Path) -> tuple[list[OnlineCover], str]:
    """Lista as capas online. Retorna (capas, origem: "github", "jsdelivr" ou "cache")."""
    cache_file = cache_dir / "online-covers.json"
    covers: list[OnlineCover] | None = None
    source = ""
    error: Exception | None = None
    try:
        covers, source = _from_github(), "github"
    except Exception as exc:  # noqa: BLE001
        error = exc
        try:
            covers, source = _from_jsdelivr(), "jsdelivr"
        except Exception:  # noqa: BLE001
            covers = None
    if covers is not None:
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps([[c.name, c.size] for c in covers], ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    else:
        try:
            covers = [OnlineCover(n, s) for n, s in json.loads(cache_file.read_text(encoding="utf-8"))]
            source = "cache"
        except (OSError, ValueError):
            raise error if error else OnlineError("online_net")
    covers = [c for c in covers if Path(c.name).suffix.lower() in IMAGE_EXTS]
    covers.sort(key=lambda c: c.title.casefold())
    return covers, source


# ---------------------------------------------------------------------------
# Associacao


def _tags(name: str) -> set[str]:
    return {t.strip().lower() for group in re.findall(r"\(([^)]*)\)", name) for t in group.split(",") if t.strip()}


def best_match(stem: str, covers: list[OnlineCover], variants: bool = True) -> OnlineCover | None:
    """Capa online para o jogo: mesmo nome; senao o mesmo nome ignorando pontuacao;
    senao o mesmo titulo sem regiao/versao, preferindo a mesma regiao."""
    folded = stem.casefold()
    for c in covers:
        if c.title.casefold() == folded:
            return c
    key = normalize_key(stem)
    for c in covers:
        if c.key == key:
            return c
    tkey = title_key(stem)
    if not tkey or not variants:
        return None
    rom_tags = _tags(stem)
    best, best_score = None, -1
    for c in covers:
        if c.tkey != tkey:
            continue
        score = 10 * len(_tags(c.title) & rom_tags)
        if "(usa" in c.title.lower():
            score += 2
        elif "europe" in c.title.lower():
            score += 1
        if score > best_score or (score == best_score and best is not None and len(c.title) < len(best.title)):
            best, best_score = c, score
    return best


def matches_search(cover: OnlineCover, query: str) -> bool:
    words = re.findall(r"[a-z0-9]+", query.lower().replace("_", "'"))
    return all(w in cover.search or w in cover.key for w in words)


# ---------------------------------------------------------------------------
# Download


def safe_file_name(name: str) -> str:
    name = Path(name.replace("\\", "/")).name
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return name or "cover.png"


def download(cover: OnlineCover, cache_dir: Path, progress: Callable[[int, int], None] | None = None,
             stop: Callable[[], bool] | None = None) -> Path:
    """Baixa a imagem para o cache local (uma vez) e retorna o caminho."""
    folder = cache_dir / "online"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / safe_file_name(cover.name)
    if target.is_file() and (not cover.size or target.stat().st_size == cover.size):
        return target
    part = target.with_name(target.name + ".part")
    for base in (RAW_BASE, MEDIA_BASE):
        url = base + urllib.parse.quote(cover.name)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp, open(part, "wb") as fh:
                total = int(resp.headers.get("Content-Length") or cover.size or 0)
                done = 0
                while True:
                    if stop and stop():
                        raise InterruptedError()
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    fh.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total)
        except urllib.error.HTTPError as exc:
            part.unlink(missing_ok=True)
            if exc.code in (403, 429):
                raise OnlineError("online_rate") from exc
            raise OnlineError("online_net", f"{cover.name}: {exc}") from exc
        except (urllib.error.URLError, OSError) as exc:
            part.unlink(missing_ok=True)
            raise OnlineError("online_net", f"{cover.name}: {exc}") from exc
        except InterruptedError:
            part.unlink(missing_ok=True)
            raise
        with open(part, "rb") as fh:
            head = fh.read(64)
        if head.startswith(b"version https://git-lfs"):
            continue  # arquivo no Git LFS: tenta o endereco de midia
        try:
            with Image.open(part) as im:
                im.verify()
        except Exception as exc:  # noqa: BLE001
            part.unlink(missing_ok=True)
            raise OnlineError("online_bad_image", cover.name) from exc
        part.replace(target)
        return target
    part.unlink(missing_ok=True)
    raise OnlineError("online_bad_image", cover.name)


def move_to_covers(cached: Path, cover_dir: Path, copy: bool = False) -> Path:
    """Move (ou copia) a imagem para a pasta de capas; nao sobrescreve uma imagem diferente."""
    cover_dir.mkdir(parents=True, exist_ok=True)
    dest = cover_dir / cached.name
    if dest.exists():
        if dest.resolve() == cached.resolve():
            return dest
        if dest.stat().st_size == cached.stat().st_size and dest.read_bytes() == cached.read_bytes():
            if not copy:
                cached.unlink(missing_ok=True)
            return dest
        stem, suffix, n = dest.stem, dest.suffix, 2
        while dest.exists():
            dest = cover_dir / f"{stem} ({n}){suffix}"
            n += 1
    if copy:
        shutil.copy2(cached, dest)
    else:
        shutil.move(str(cached), str(dest))
    return dest


def scan_local(folder: Path, stop: Callable[[], bool] | None = None, progress: Callable[[int], None] | None = None) -> dict[str, Path]:
    """Imagens PNG/JPG de uma pasta do computador (com subpastas). Retorna nome -> caminho."""
    found: dict[str, Path] = {}
    for path in folder.rglob("*"):
        if stop and stop():
            raise InterruptedError()
        try:
            if path.suffix.lower() in IMAGE_EXTS and path.is_file():
                found.setdefault(path.name, path)
                if progress and len(found) % 50 == 0:
                    progress(len(found))
        except OSError:
            continue
    return found
