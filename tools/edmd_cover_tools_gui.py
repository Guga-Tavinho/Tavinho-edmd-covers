"""EDMD Cover Tools: interface grafica para montar os .PAK de capas do EverDrive-MD.

Lista os jogos do cartao SD com a capa de cada um, mostra a capa ja convertida
como vai aparecer no Mega Drive, a capa que ja esta gravada no cartao, e gera
os arquivos 0.PAK e A.PAK a Z.PAK.
"""

from __future__ import annotations

import ctypes
import json
import os
import queue
import subprocess
import sys
import threading
import traceback
import webbrowser
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageDraw, ImageOps, ImageTk

import edmd_cover_engine as eng
import edmd_firmware as fwm
import edmd_menu_preview as menu
import edmd_online as online
from edmd_cover_tools_lang import LANGUAGES, TEXT

APP_NAME = "EDMD Cover Tools"
APP_VERSION = "2.0"
LINKS = [
    ("Instagram", "https://instagram.com/tavinho.games"),
    ("YouTube", "https://youtube.com/@tavinho-games"),
    ("GitHub", "https://github.com/Guga-Tavinho/Tavinho-edmd-covers"),
]


# ---------------------------------------------------------------------------
# Aparencia (mesma paleta da Multi Tools SummerCart64)


class Theme:
    Sidebar = "#1c1f26"
    SidebarHover = "#2c303a"
    SidebarActive = "#343a48"
    SidebarText = "#d6dae2"
    SidebarMuted = "#848b99"
    Accent = "#007acc"
    AccentDark = "#0060a8"
    PageBack = "#fafafb"
    Card = "#ffffff"
    Border = "#e2e4e9"
    Text = "#1e2128"
    Muted = "#646a76"
    LogBack = "#181a1f"
    LogText = "#cdd2da"
    Success = "#1e8449"
    Warning = "#b9770e"
    Error = "#c0392b"
    ThumbBack = "#24272e"
    Banner = "#e8f1fb"
    Button = "#e9ecf1"
    ButtonHover = "#dde1e8"


def resource_path(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / name


# ---------------------------------------------------------------------------
# Configuracoes


class Settings:
    def __init__(self) -> None:
        self.path = eng.app_data_dir() / "settings.json"
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(self.data, dict):
                self.data = {}
        except (OSError, json.JSONDecodeError):
            self.data = {}

    def get(self, key: str, default=None):
        return self.data.get(key, default)

    def set(self, key: str, value) -> None:
        if self.data.get(key) == value:
            return
        self.data[key] = value
        try:
            self.path.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass


def windows_language() -> str:
    try:
        lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
        return {0x16: "pt", 0x0A: "es"}.get(lang_id, "en")
    except Exception:
        return "pt"


def removable_drives() -> list[str]:
    drives: list[str] = []
    try:
        k32 = ctypes.windll.kernel32
        old = k32.SetErrorMode(1)  # sem janela "insira um disco"
        try:
            mask = k32.GetLogicalDrives()
            for i in range(26):
                if not (mask >> i) & 1:
                    continue
                root = f"{chr(65 + i)}:\\"
                if k32.GetDriveTypeW(root) == 2 and os.path.isdir(root):
                    drives.append(root)
        finally:
            k32.SetErrorMode(old)
    except Exception:
        pass
    return drives


def looks_like_everdrive(root: str) -> bool:
    p = Path(root)
    try:
        if (p / "EDMD").is_dir() or (p / "MDOS.BIN").is_file():
            return True
        return any((p / f"{letter}.PAK").is_file() for letter in eng.PACK_LETTERS)
    except OSError:
        return False


def open_path(path: Path) -> None:
    try:
        os.startfile(str(path))  # type: ignore[attr-defined]
    except Exception:
        subprocess.Popen(["explorer", str(path)])


def show_in_explorer(path: Path) -> None:
    subprocess.Popen(["explorer", "/select,", str(path)])


def fit_image(img: Image.Image, width: int, height: int, nearest: bool = False) -> Image.Image:
    scale = min(width / img.width, height / img.height)
    if nearest and scale >= 1:
        scale = max(1, int(scale))
    else:
        nearest = False
    size = (max(1, round(img.width * scale)), max(1, round(img.height * scale)))
    return img.resize(size, Image.Resampling.NEAREST if nearest else Image.Resampling.LANCZOS)


def crop_image(img: Image.Image, crop: eng.Crop | None) -> Image.Image:
    box = crop or eng.auto_crop(img.width, img.height)
    left, top, right, bottom = box
    return img.crop((round(left * img.width), round(top * img.height), round(right * img.width), round(bottom * img.height)))


# ---------------------------------------------------------------------------
# Botao plano


class FlatButton(tk.Label):
    KINDS = {
        "accent": (Theme.Accent, "#ffffff", Theme.AccentDark),
        "normal": (Theme.Button, Theme.Text, Theme.ButtonHover),
        "nav": (Theme.Sidebar, Theme.SidebarText, Theme.SidebarHover),
        "lang": (Theme.SidebarHover, Theme.SidebarText, Theme.SidebarActive),
        "seg": (Theme.Button, Theme.Text, Theme.ButtonHover),
        "link": (Theme.Sidebar, Theme.SidebarMuted, Theme.Sidebar),
    }

    def __init__(self, master, text: str, command: Callable[[], None] | None = None, kind: str = "normal", font=None, anchor="center", padx=14, pady=6, **kw) -> None:
        self.kind = kind
        self.bg, self.fg, self.hover = self.KINDS[kind]
        self.command = command
        self.enabled = True
        self.active = False
        super().__init__(master, text=text, bg=self.bg, fg=self.fg, cursor="hand2", font=font, anchor=anchor, padx=padx, pady=pady, **kw)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonRelease-1>", self._click)

    def _colors(self, hover: bool = False) -> tuple[str, str]:
        if not self.enabled:
            return ("#a0aab6" if self.kind == "accent" else Theme.Button, "#ffffff" if self.kind == "accent" else "#9aa0aa")
        if self.active:
            if self.kind == "nav":
                return Theme.SidebarActive, "#ffffff"
            if self.kind in ("lang", "seg"):
                return Theme.Accent, "#ffffff"
        if self.kind == "link":
            return self.bg, ("#ffffff" if hover else self.fg)
        return (self.hover if hover else self.bg), self.fg

    def _apply(self, hover: bool = False) -> None:
        bg, fg = self._colors(hover)
        self.configure(bg=bg, fg=fg)

    def _enter(self, _e=None) -> None:
        if self.enabled:
            self._apply(True)

    def _leave(self, _e=None) -> None:
        self._apply(False)

    def _click(self, e=None) -> None:
        if not self.enabled or self.command is None:
            return
        if e is not None and not (0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height()):
            return
        self.command()

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        self._apply()

    def set_active(self, active: bool) -> None:
        self.active = active
        self._apply()


class PreviewCanvas(tk.Canvas):
    """Area escura que mostra uma capa ajustada ao espaco disponivel."""

    def __init__(self, master, width: int, height: int, **kw) -> None:
        super().__init__(master, width=width, height=height, bg=Theme.ThumbBack, highlightthickness=0, **kw)
        self.src: Image.Image | None = None
        self.nearest = False
        self.message = ""
        self.photo = None
        self.bind("<Configure>", lambda _e: self.render())

    def show_image(self, img: Image.Image | None, nearest: bool, empty_text: str = "") -> None:
        self.src, self.nearest, self.message = img, nearest, empty_text
        self.render()

    def show_text(self, text: str) -> None:
        self.src, self.message = None, text
        self.render()

    def render(self) -> None:
        self.delete("all")
        w, h = max(1, self.winfo_width()), max(1, self.winfo_height())
        if self.src is None:
            if self.message:
                self.create_text(w // 2, h // 2, text=self.message, fill="#8a909c")
            return
        img = fit_image(self.src, w - 8, h - 8, nearest=self.nearest)
        if img.width > w or img.height > h:
            img = fit_image(self.src, w - 8, h - 8)
        self.photo = ImageTk.PhotoImage(img)
        self.create_image(w // 2, h // 2, image=self.photo)


# ---------------------------------------------------------------------------
# Aplicativo


FILTERS = ["filter_all", "filter_with", "filter_without", "filter_manual", "filter_new", "filter_lost", "filter_sd"]
VIEWS = ("ed", "orig")


class App:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.settings = Settings()
        self.lang = self.settings.get("language") or windows_language()
        if self.lang not in TEXT:
            self.lang = "pt"
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        self.cache = eng.ConvertCache()
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.thumb_pool = ThreadPoolExecutor(max_workers=2)
        self.uiq: queue.Queue = queue.Queue()
        self.lib = eng.Library()
        self.busy = False
        self.scan_gen = 0
        self.preview_token = 0
        self.preview_after: str | None = None
        self.selected: eng.Game | None = None
        self.view_mode = self.settings.get("view", "ed")
        if self.view_mode not in VIEWS:
            self.view_mode = "ed"
        self.preview_image: Image.Image | None = None
        self.preview_nearest = True
        self.sd_same: bool | None = None
        self.online: list[online.OnlineCover] | None = None
        self.online_source = ""
        self.online_loading = False
        self.fw_list: dict[str, fwm.Firmware] | None = None
        self.fw_source = ""
        self.fw_error = ""
        self.fw_loading = False
        self.fw_lang = tk.StringVar(value=self.settings.get("fw_lang") or (self.lang if self.lang in fwm.FIRMWARE_LANGS else "pt"))
        self.thumbs: dict = {}
        self.thumb_pending: set = set()
        self.key_items: dict[str, dict] = {"games": defaultdict(set)}
        self.iid_game: dict[str, eng.Game] = {}
        self.log_buffer: list[tuple[str, str]] = []
        self.preview_photo = None
        self.page = self.settings.get("page", "games")

        self.tw, self.th = self.s(34), self.s(42)
        self.cw, self.ch = self.s(336), self.s(320)
        self.placeholder = ImageTk.PhotoImage(self._placeholder_image(self.tw, self.th))

        self.rom_var = tk.StringVar(value=self.settings.get("rom_dir", ""))
        legacy = str(self.settings.get("cover_dir", "") or "").strip().strip('"')
        self.library_dir = Path(legacy) if legacy and Path(legacy).is_dir() else eng.app_data_dir() / "capas"
        self.library_dir.mkdir(parents=True, exist_ok=True)
        self.out_var = tk.StringVar(value=self.settings.get("out_dir", ""))
        self.report_var = tk.StringVar(value=self.settings.get("report_dir", str(eng.app_data_dir() / "relatorios")))
        self.map_var = tk.StringVar()
        self.crop_var = tk.StringVar()
        self.relative_var = tk.BooleanVar(value=self.settings.get("relative", True))
        self.variants_var = tk.BooleanVar(value=self.settings.get("variants", True))
        self.backup_var = tk.BooleanVar(value=self.settings.get("backup", True))
        self.keep_var = tk.BooleanVar(value=self.settings.get("keep_sd", True))
        self.rebuild_var = tk.BooleanVar(value=self.settings.get("rebuild", False))
        self.search_var = tk.StringVar()
        self.filter_var = tk.StringVar()
        self.letter_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._schedule_refresh())
        self._refresh_after: str | None = None

        self._setup_fonts_and_style()
        self.build_ui()
        self._poll()
        self.root.after(50, self._startup)

    # ----- utilidades ------------------------------------------------------

    def s(self, value: float) -> int:
        return int(round(value * self.scale))

    def t(self, key: str, **kw) -> str:
        text = TEXT[self.lang][key]
        return text.format(**kw) if kw else text

    def post(self, fn: Callable, *args) -> None:
        self.uiq.put((fn, args))

    def _poll(self) -> None:
        try:
            for _ in range(200):
                fn, args = self.uiq.get_nowait()
                try:
                    fn(*args)
                except Exception:
                    traceback.print_exc()
        except queue.Empty:
            pass
        self.root.after(30, self._poll)

    def _placeholder_image(self, w: int, h: int, label: str = "MD") -> Image.Image:
        img = Image.new("RGB", (w, h), Theme.ThumbBack)
        d = ImageDraw.Draw(img)
        d.rectangle((0, 0, w - 1, h - 1), outline="#3a3e48")
        try:
            box = d.textbbox((0, 0), label)
            d.text(((w - (box[2] - box[0])) / 2, (h - (box[3] - box[1])) / 2 - 1), label, fill="#6e7480")
        except Exception:
            pass
        return img

    def _setup_fonts_and_style(self) -> None:
        self.f_base = tkfont.Font(family="Segoe UI", size=10)
        self.f_small = tkfont.Font(family="Segoe UI", size=9)
        self.f_title = tkfont.Font(family="Segoe UI Semibold", size=16)
        self.f_brand = tkfont.Font(family="Segoe UI Semibold", size=13)
        self.f_section = tkfont.Font(family="Segoe UI Semibold", size=8)
        self.f_bold = tkfont.Font(family="Segoe UI Semibold", size=10)
        self.f_game = tkfont.Font(family="Segoe UI Semibold", size=12)
        self.f_mono = tkfont.Font(family="Consolas", size=9)
        self.root.option_add("*Font", self.f_base)

        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(".", font=self.f_base, background=Theme.PageBack, foreground=Theme.Text)
        style.configure("Treeview", rowheight=self.th + self.s(6), background=Theme.Card, fieldbackground=Theme.Card, bordercolor=Theme.Border, borderwidth=0, font=self.f_base)
        style.configure("Treeview.Heading", font=self.f_section, background="#f1f2f5", foreground=Theme.Muted, relief="flat", bordercolor=Theme.Border, padding=(self.s(6), self.s(5)))
        style.map("Treeview.Heading", background=[("active", "#e7e9ee")])
        style.map("Treeview", background=[("selected", Theme.Accent)], foreground=[("selected", "#ffffff")])
        style.configure("TEntry", padding=self.s(4), fieldbackground=Theme.Card, bordercolor="#cfd3da", lightcolor="#cfd3da")
        style.configure("TCombobox", padding=self.s(3), fieldbackground=Theme.Card, bordercolor="#cfd3da", lightcolor="#cfd3da", arrowsize=self.s(13))
        style.map("TCombobox", fieldbackground=[("readonly", Theme.Card)], selectbackground=[("readonly", Theme.Card)], selectforeground=[("readonly", Theme.Text)])
        style.configure("TCheckbutton", background=Theme.PageBack, font=self.f_base)
        style.configure("Card.TCheckbutton", background=Theme.Card, font=self.f_base)
        style.configure("Card.TRadiobutton", background=Theme.Card, font=self.f_base)
        style.configure("Banner.Horizontal.TProgressbar", troughcolor="#d3e2f3", background=Theme.Accent, bordercolor=Theme.Banner, lightcolor=Theme.Accent, darkcolor=Theme.Accent, thickness=self.s(10))
        style.configure("TPanedwindow", background=Theme.Border)
        style.configure("Vertical.TScrollbar", background="#e3e6eb", troughcolor=Theme.Card, bordercolor=Theme.Card, arrowcolor=Theme.Muted, gripcount=0)

    # ----- caminhos ----------------------------------------------------------

    def rom_root(self) -> Path | None:
        value = self.rom_var.get().strip().strip('"')
        return Path(value) if value and Path(value).is_dir() else None

    def cover_dir(self) -> Path:
        """Onde ficam as capas encontradas (localmente ou online) e as escolhas manuais."""
        self.library_dir.mkdir(parents=True, exist_ok=True)
        return self.library_dir

    def out_dir(self) -> Path | None:
        value = self.out_var.get().strip().strip('"')
        if value:
            return Path(value)
        return self.rom_root()

    def _default_file(self, name: str) -> Path:
        base = self.cover_dir() or eng.app_data_dir()
        return base / name

    def map_path(self) -> Path:
        value = self.map_var.get().strip().strip('"')
        return Path(value) if value else self._default_file(eng.MAP_FILE_NAME)

    def crop_path(self) -> Path:
        value = self.crop_var.get().strip().strip('"')
        return Path(value) if value else self._default_file(eng.CROP_FILE_NAME)

    # ----- montagem da janela ---------------------------------------------

    def build_ui(self) -> None:
        for child in self.root.winfo_children():
            if not isinstance(child, tk.Toplevel):
                child.destroy()
        self.root.title(f"{APP_NAME} {APP_VERSION}")
        self.root.configure(bg=Theme.PageBack)
        self.nav_buttons: dict[str, FlatButton] = {}
        self.pages: dict[str, tk.Frame] = {}

        self._build_sidebar()
        main = tk.Frame(self.root, bg=Theme.PageBack)
        main.pack(side="left", fill="both", expand=True)
        self._build_topbar(main)
        self._build_banner(main)

        split = tk.PanedWindow(main, orient="vertical", bg=Theme.Border, sashwidth=self.s(5), bd=0, showhandle=False)
        split.pack(fill="both", expand=True)
        host = tk.Frame(split, bg=Theme.PageBack)
        host.grid_rowconfigure(0, weight=1)
        host.grid_columnconfigure(0, weight=1)
        log = self._build_log(split)
        split.add(host, stretch="always", minsize=self.s(380))
        split.add(log, stretch="never", height=self.s(96), minsize=self.s(50))

        self._build_games_page(host)
        self._build_generate_page(host)
        self._build_firmware_page(host)
        self._build_about_page(host)
        self.show_page(self.page if self.page in self.pages else "games")
        for level, text in self.log_buffer:
            self._log_insert(text, level)

    def _build_sidebar(self) -> None:
        bar = tk.Frame(self.root, bg=Theme.Sidebar, width=self.s(232))
        bar.pack(side="left", fill="y")
        bar.pack_propagate(False)

        brand = tk.Frame(bar, bg=Theme.Sidebar)
        brand.pack(fill="x", padx=self.s(18), pady=(self.s(20), self.s(18)))
        tk.Label(brand, text=APP_NAME, bg=Theme.Sidebar, fg="#ffffff", font=self.f_brand, anchor="w").pack(fill="x")
        tk.Label(brand, text=self.t("app_sub"), bg=Theme.Sidebar, fg=Theme.SidebarMuted, font=self.f_small, anchor="w").pack(fill="x")

        def group(text: str) -> None:
            tk.Label(bar, text=text, bg=Theme.Sidebar, fg=Theme.SidebarMuted, font=self.f_section, anchor="w").pack(fill="x", padx=self.s(18), pady=(self.s(10), self.s(4)))

        def nav(page: str, key: str) -> None:
            b = FlatButton(bar, "   " + self.t(key), lambda: self.show_page(page), kind="nav", anchor="w", pady=self.s(8), font=self.f_base)
            b.pack(fill="x", padx=self.s(6), pady=1)
            self.nav_buttons[page] = b

        group(self.t("nav_group_main"))
        nav("games", "nav_games")
        nav("generate", "nav_generate")
        nav("firmware", "nav_firmware")
        group(self.t("nav_group_other"))
        nav("about", "nav_about")

        bottom = tk.Frame(bar, bg=Theme.Sidebar)
        bottom.pack(side="bottom", fill="x", padx=self.s(14), pady=self.s(14))
        tk.Label(bottom, text=self.t("language"), bg=Theme.Sidebar, fg=Theme.SidebarMuted, font=self.f_section, anchor="w").pack(fill="x", pady=(0, self.s(4)))
        langs = tk.Frame(bottom, bg=Theme.Sidebar)
        langs.pack(fill="x")
        for code, label in LANGUAGES.items():
            b = FlatButton(langs, label, lambda c=code: self.set_language(c), kind="lang", font=self.f_small, padx=self.s(6), pady=self.s(4))
            b.set_active(code == self.lang)
            b.pack(side="left", expand=True, fill="x", padx=1)
        links = tk.Frame(bottom, bg=Theme.Sidebar)
        links.pack(fill="x", pady=(self.s(12), 0))
        for name, url in LINKS:
            FlatButton(links, name, lambda u=url: self.open_url(u), kind="link", font=self.f_small, padx=0, pady=0).pack(side="left", padx=(0, self.s(12)))
        tk.Label(bottom, text="Tavinho Games  ·  " + self.t("version", v=APP_VERSION), bg=Theme.Sidebar, fg=Theme.SidebarMuted, font=self.f_small, anchor="w").pack(fill="x", pady=(self.s(8), 0))

    def _build_topbar(self, parent: tk.Frame) -> None:
        top = tk.Frame(parent, bg=Theme.Card)
        top.pack(fill="x")
        tk.Frame(parent, bg=Theme.Border, height=1).pack(fill="x")
        grid = tk.Frame(top, bg=Theme.Card)
        grid.pack(fill="x", padx=self.s(18), pady=self.s(10))
        grid.grid_columnconfigure(1, weight=1)

        tk.Label(grid, text=self.t("rom_root"), bg=Theme.Card, fg=Theme.Muted, font=self.f_bold).grid(row=0, column=0, sticky="w", padx=(0, self.s(12)))
        self.rom_combo = ttk.Combobox(grid, textvariable=self.rom_var, values=removable_drives())
        self.rom_combo.grid(row=0, column=1, sticky="ew", pady=self.s(3))
        self.rom_combo.bind("<<ComboboxSelected>>", lambda _e: self.on_paths_changed())
        self.rom_combo.bind("<Return>", lambda _e: self.on_paths_changed())
        self.rom_combo.bind("<Button-1>", lambda _e: self.rom_combo.configure(values=removable_drives()), add="+")
        FlatButton(grid, self.t("browse"), lambda: self.choose_dir(self.rom_var, self.on_paths_changed)).grid(row=0, column=2, padx=(self.s(8), 0))
        FlatButton(grid, "⟳  " + self.t("refresh"), self.rescan).grid(row=0, column=3, padx=(self.s(6), 0))

        self.top_status = tk.Label(grid, text="", bg=Theme.Card, fg=Theme.Success, font=self.f_small, anchor="w")
        self.top_status.grid(row=0, column=4, sticky="w", padx=(self.s(10), 0))

    def _build_banner(self, parent: tk.Frame) -> None:
        self.banner = tk.Frame(parent, bg=Theme.Banner)
        inner = tk.Frame(self.banner, bg=Theme.Banner)
        inner.pack(fill="x", padx=self.s(18), pady=self.s(8))
        inner.grid_columnconfigure(1, weight=1)
        self.banner_text = tk.Label(inner, text="", bg=Theme.Banner, fg=Theme.Text, font=self.f_bold, anchor="w", width=34)
        self.banner_text.grid(row=0, column=0, sticky="w")
        self.banner_bar = ttk.Progressbar(inner, style="Banner.Horizontal.TProgressbar", maximum=100)
        self.banner_bar.grid(row=0, column=1, sticky="ew", padx=self.s(12))
        self.banner_pct = tk.Label(inner, text="", bg=Theme.Banner, fg=Theme.AccentDark, font=self.f_game, width=5, anchor="e")
        self.banner_pct.grid(row=0, column=2)
        self.banner_anchor = parent.winfo_children()[1]  # linha abaixo do topo

    def _build_log(self, parent) -> tk.Frame:
        frame = tk.Frame(parent, bg=Theme.LogBack)
        head = tk.Frame(frame, bg=Theme.LogBack)
        head.pack(fill="x", padx=self.s(14), pady=(self.s(6), 0))
        tk.Label(head, text=self.t("log").upper(), bg=Theme.LogBack, fg=Theme.SidebarMuted, font=self.f_section).pack(side="left")
        clear = tk.Label(head, text=self.t("clear"), bg=Theme.LogBack, fg=Theme.SidebarMuted, font=self.f_small, cursor="hand2")
        clear.pack(side="right")
        clear.bind("<Button-1>", lambda _e: self.clear_log())
        self.log_text = tk.Text(frame, bg=Theme.LogBack, fg=Theme.LogText, font=self.f_mono, bd=0, highlightthickness=0, wrap="word", height=5, padx=self.s(14), pady=self.s(4), insertbackground=Theme.LogText)
        self.log_text.pack(fill="both", expand=True)
        self.log_text.tag_configure("ok", foreground="#7fd69b")
        self.log_text.tag_configure("warn", foreground="#f0c36a")
        self.log_text.tag_configure("error", foreground="#ff8a7a")
        self.log_text.configure(state="disabled")
        return frame

    def _page(self, parent: tk.Frame, key: str, title: str, subtitle: str = "") -> tk.Frame:
        page = tk.Frame(parent, bg=Theme.PageBack)
        page.grid(row=0, column=0, sticky="nsew")
        head = tk.Frame(page, bg=Theme.PageBack)
        head.pack(fill="x", padx=self.s(22), pady=(self.s(16), self.s(8)))
        tk.Label(head, text=title, bg=Theme.PageBack, fg=Theme.Text, font=self.f_title, anchor="w").pack(fill="x")
        sub = tk.Label(head, text=subtitle, bg=Theme.PageBack, fg=Theme.Muted, anchor="w", justify="left")
        sub.pack(fill="x")
        page.subtitle = sub  # type: ignore[attr-defined]
        page.head = head  # type: ignore[attr-defined]
        self.pages[key] = page
        return page

    # ----- pagina: meus jogos ---------------------------------------------

    def _build_games_page(self, host: tk.Frame) -> None:
        page = self._page(host, "games", self.t("games_title"))
        self.games_sub = page.subtitle  # type: ignore[attr-defined]

        tools = tk.Frame(page, bg=Theme.PageBack)
        tools.pack(fill="x", padx=self.s(22), pady=(0, self.s(8)))
        tk.Label(tools, text=self.t("search"), bg=Theme.PageBack, fg=Theme.Muted).pack(side="left")
        search = ttk.Entry(tools, textvariable=self.search_var, width=34)
        search.pack(side="left", padx=(self.s(6), self.s(12)))
        self.filter_combo = ttk.Combobox(tools, state="readonly", width=30, values=[self.t(k) for k in FILTERS])
        self.filter_combo.current(min(self.settings.get("filter", 0), len(FILTERS) - 1))
        self.filter_combo.pack(side="left", padx=(0, self.s(8)))
        self.filter_combo.bind("<<ComboboxSelected>>", lambda _e: (self.settings.set("filter", self.filter_combo.current()), self.refresh_games()))
        self.letter_combo = ttk.Combobox(tools, state="readonly", width=16, values=[self.t("letter_all")] + [f"{l}.PAK" for l in eng.PACK_LETTERS])
        self.letter_combo.current(0)
        self.letter_combo.pack(side="left")
        self.letter_combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh_games())
        self.b_export = FlatButton(tools, self.t("export_nocover"), self.action_export_nocover)
        self.b_export.pack(side="left", padx=(self.s(8), 0))
        # Acoes da lista, na linha do titulo.
        actions = tk.Frame(page.head, bg=Theme.PageBack)  # type: ignore[attr-defined]
        actions.place(relx=1.0, rely=0.5, anchor="e")
        self.b_local_bulk = FlatButton(actions, self.t("local_bulk"), self.action_local_bulk)
        self.b_local_bulk.pack(side="left")
        self.b_online_bulk = FlatButton(actions, self.t("online_bulk"), self.action_online_bulk)
        self.b_online_bulk.pack(side="left", padx=(self.s(6), 0))
        self.b_delete_all = FlatButton(actions, self.t("delete_all"), self.action_delete_all)
        self.b_delete_all.pack(side="left", padx=(self.s(6), 0))

        body = tk.Frame(page, bg=Theme.PageBack)
        body.pack(fill="both", expand=True, padx=self.s(22), pady=(0, self.s(14)))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)

        list_frame = tk.Frame(body, bg=Theme.Border, bd=0)
        list_frame.grid(row=0, column=0, sticky="nsew")
        list_inner = tk.Frame(list_frame, bg=Theme.Card)
        list_inner.pack(fill="both", expand=True, padx=1, pady=1)
        self.tree = ttk.Treeview(list_inner, columns=("pack", "cover", "sd"), show="tree headings", selectmode="browse")
        self.tree.heading("#0", text=self.t("col_name"), anchor="w")
        self.tree.heading("pack", text=self.t("col_pack"), anchor="w")
        self.tree.heading("cover", text=self.t("col_cover"), anchor="w")
        self.tree.heading("sd", text=self.t("col_sd"), anchor="w")
        self.tree.column("#0", width=self.s(380), minwidth=self.s(200), stretch=True)
        self.tree.column("pack", width=self.s(64), stretch=False)
        self.tree.column("cover", width=self.s(150), stretch=False)
        self.tree.column("sd", width=self.s(86), stretch=False)
        self.tree.tag_configure("nocover", foreground=Theme.Muted)
        self.tree.tag_configure("lost", foreground=Theme.Warning)
        sb = ttk.Scrollbar(list_inner, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.on_game_selected())
        self.tree.bind("<Double-1>", lambda e: self.tree.identify_row(e.y) and self.action_choose())
        self.tree.bind("<Button-3>", self.on_game_context)

        self._build_details(body)

        self.game_menu = tk.Menu(self.root, tearoff=0)
        self.game_menu.add_command(label=self.t("ctx_choose"), command=self.action_choose)
        self.game_menu.add_command(label=self.t("ctx_online"), command=self.action_online)
        self.game_menu.add_command(label=self.t("ctx_crop"), command=self.action_crop)
        self.game_menu.add_separator()
        self.game_menu.add_command(label=self.t("ctx_auto"), command=self.action_auto)
        self.game_menu.add_command(label=self.t("ctx_none"), command=self.action_none)
        self.game_menu.add_command(label=self.t("write_sd"), command=self.action_write)
        self.game_menu.add_separator()
        self.game_menu.add_command(label=self.t("ctx_open_rom"), command=lambda: self.selected and show_in_explorer(self.selected.rom))

    def _build_details(self, body: tk.Frame) -> None:
        outer = tk.Frame(body, bg=Theme.Border)
        outer.grid(row=0, column=1, sticky="ns", padx=(self.s(14), 0))
        card = tk.Frame(outer, bg=Theme.Card, width=self.cw + self.s(40))
        card.pack(fill="both", expand=True, padx=1, pady=1)
        card.pack_propagate(False)
        pad = self.s(20)
        wrap = self.cw + self.s(4)

        self.d_title = tk.Label(card, text=self.t("no_selection"), bg=Theme.Card, fg=Theme.Text, font=self.f_game, anchor="w", justify="left", wraplength=wrap)
        self.d_title.pack(fill="x", padx=pad, pady=(self.s(16), 0))
        self.d_path = tk.Label(card, text="", bg=Theme.Card, fg=Theme.Muted, font=self.f_small, anchor="w", justify="left", wraplength=wrap)
        self.d_path.pack(fill="x", padx=pad)

        seg = tk.Frame(card, bg=Theme.Card)
        seg.pack(fill="x", padx=pad, pady=(self.s(12), self.s(6)))
        self.seg_buttons: dict[str, FlatButton] = {}
        for mode, key in (("ed", "view_ed"), ("orig", "view_orig")):
            b = FlatButton(seg, self.t(key), lambda m=mode: self.set_view(m), kind="seg", font=self.f_small, padx=self.s(8), pady=self.s(4))
            b.pack(side="left", expand=True, fill="x", padx=(0, 1))
            self.seg_buttons[mode] = b
        self._update_seg()

        # De baixo para cima: botoes, informacoes; a previa ocupa o que sobrar.
        buttons = tk.Frame(card, bg=Theme.Card)
        buttons.pack(side="bottom", fill="x", padx=pad, pady=(self.s(8), self.s(16)))
        info = tk.Frame(card, bg=Theme.Card)
        info.pack(side="bottom", fill="x", padx=pad)
        self.d_cover = tk.Label(info, text="", bg=Theme.Card, fg=Theme.Text, anchor="w", justify="left", wraplength=wrap)
        self.d_cover.pack(fill="x", pady=(self.s(8), 0))
        self.d_source = tk.Label(info, text="", bg=Theme.Card, fg=Theme.Muted, font=self.f_small, anchor="w", justify="left", wraplength=wrap)
        self.d_source.pack(fill="x")
        self.d_pack = tk.Label(info, text="", bg=Theme.Card, fg=Theme.Muted, font=self.f_small, anchor="w", justify="left", wraplength=wrap)
        self.d_pack.pack(fill="x")
        self.d_sd = tk.Label(info, text="", bg=Theme.Card, fg=Theme.Muted, font=self.f_small, anchor="w", justify="left", wraplength=wrap)
        self.d_sd.pack(fill="x", pady=(self.s(2), 0))

        tk.Label(card, text=self.t("ed_hint"), bg=Theme.Card, fg=Theme.Muted, font=self.f_small, anchor="w").pack(side="bottom", fill="x", padx=pad, pady=(self.s(2), 0))
        self.canvas = PreviewCanvas(card, self.cw, self.s(160), cursor="hand2")
        self.canvas.pack(fill="both", expand=True, padx=pad)
        self.canvas.bind("<Button-1>", lambda _e: self.open_zoom())

        buttons.grid_columnconfigure(0, weight=1, uniform="b")
        buttons.grid_columnconfigure(1, weight=1, uniform="b")
        self.b_choose = FlatButton(buttons, self.t("choose_cover"), self.action_choose, kind="accent", font=self.f_bold)
        self.b_choose.grid(row=0, column=0, sticky="ew", padx=(0, self.s(3)), pady=(0, self.s(6)))
        self.b_online = FlatButton(buttons, self.t("online_search"), self.action_online, kind="accent", font=self.f_bold)
        self.b_online.grid(row=0, column=1, sticky="ew", padx=(self.s(3), 0), pady=(0, self.s(6)))
        self.b_crop = FlatButton(buttons, self.t("adjust_crop"), self.action_crop)
        self.b_crop.grid(row=1, column=0, sticky="ew", padx=(0, self.s(3)), pady=(0, self.s(6)))
        self.b_show = FlatButton(buttons, self.t("show_file"), lambda: self.selected and self.selected.cover and show_in_explorer(self.selected.cover))
        self.b_show.grid(row=1, column=1, sticky="ew", padx=(self.s(3), 0), pady=(0, self.s(6)))
        self.b_auto = FlatButton(buttons, self.t("use_auto"), self.action_auto)
        self.b_auto.grid(row=2, column=0, sticky="ew", padx=(0, self.s(3)))
        self.b_none = FlatButton(buttons, self.t("set_none"), self.action_none)
        self.b_none.grid(row=2, column=1, sticky="ew", padx=(self.s(3), 0))
        self.b_write = FlatButton(buttons, self.t("write_sd"), self.action_write, kind="accent", font=self.f_bold)
        self.b_write.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(self.s(6), 0))
        self._update_detail_buttons()

    # ----- pagina: gerar ---------------------------------------------------

    def _section(self, parent: tk.Frame, title: str) -> tk.Frame:
        tk.Label(parent, text=title, bg=Theme.PageBack, fg=Theme.Muted, font=self.f_section, anchor="w").pack(fill="x", pady=(self.s(12), self.s(4)))
        outer = tk.Frame(parent, bg=Theme.Border)
        outer.pack(fill="x")
        card = tk.Frame(outer, bg=Theme.Card)
        card.pack(fill="x", padx=1, pady=1)
        inner = tk.Frame(card, bg=Theme.Card)
        inner.pack(fill="x", padx=self.s(16), pady=self.s(12))
        return inner

    def _path_field(self, parent: tk.Frame, row: int, label: str, var: tk.StringVar, pick: Callable[[], None], on_commit: Callable[[], None] | None = None) -> None:
        tk.Label(parent, text=label, bg=Theme.Card, fg=Theme.Text, anchor="w").grid(row=row, column=0, sticky="w", padx=(0, self.s(12)), pady=self.s(3))
        entry = ttk.Entry(parent, textvariable=var)
        entry.grid(row=row, column=1, sticky="ew", pady=self.s(3))
        if on_commit:
            entry.bind("<Return>", lambda _e: on_commit())
            entry.bind("<FocusOut>", lambda _e: on_commit())
        FlatButton(parent, self.t("browse"), pick).grid(row=row, column=2, padx=(self.s(8), 0), pady=self.s(3))

    def _build_generate_page(self, host: tk.Frame) -> None:
        page = self._page(host, "generate", self.t("gen_title"), self.t("gen_sub"))
        canvas = tk.Canvas(page, bg=Theme.PageBack, highlightthickness=0)
        sb = ttk.Scrollbar(page, orient="vertical", command=canvas.yview)
        content = tk.Frame(canvas, bg=Theme.PageBack)
        win = canvas.create_window(0, 0, window=content, anchor="nw")
        content.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width - self.s(44)))
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        canvas.pack(fill="both", expand=True, padx=(self.s(22), 0))
        canvas.bind("<Enter>", lambda _e: canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-e.delta / 120), "units")))
        canvas.bind("<Leave>", lambda _e: canvas.unbind_all("<MouseWheel>"))

        out = self._section(content, self.t("sec_output"))
        out.grid_columnconfigure(1, weight=1)
        self._path_field(out, 0, self.t("out_dir"), self.out_var, lambda: self.choose_dir(self.out_var, self.on_out_changed), self.on_out_changed)
        tk.Label(out, text=self.t("out_hint"), bg=Theme.Card, fg=Theme.Muted, font=self.f_small, anchor="w").grid(row=1, column=1, sticky="w")
        self._path_field(out, 2, self.t("report_dir"), self.report_var, lambda: self.choose_dir(self.report_var, lambda: self.settings.set("report_dir", self.report_var.get())))
        ttk.Checkbutton(out, text=self.t("opt_backup"), variable=self.backup_var, style="Card.TCheckbutton", command=lambda: self.settings.set("backup", self.backup_var.get())).grid(row=3, column=1, sticky="w", pady=(self.s(6), 0))
        ttk.Checkbutton(out, text=self.t("opt_rebuild"), variable=self.rebuild_var, style="Card.TCheckbutton", command=lambda: self.settings.set("rebuild", self.rebuild_var.get())).grid(row=4, column=1, sticky="w", pady=(self.s(6), 0))
        tk.Label(out, text=self.t("opt_rebuild_hint"), bg=Theme.Card, fg=Theme.Muted, font=self.f_small, anchor="w", justify="left", wraplength=self.s(620)).grid(row=5, column=1, sticky="w", padx=(self.s(24), 0))

        match = self._section(content, self.t("sec_match"))
        ttk.Checkbutton(match, text=self.t("opt_relative"), variable=self.relative_var, style="Card.TCheckbutton", command=self.on_match_options).pack(anchor="w")
        tk.Label(match, text=self.t("opt_relative_off"), bg=Theme.Card, fg=Theme.Muted, font=self.f_small, anchor="w").pack(anchor="w", padx=(self.s(24), 0))
        self.variants_check = ttk.Checkbutton(match, text=self.t("opt_variants"), variable=self.variants_var, style="Card.TCheckbutton", command=self.on_match_options)
        self.variants_check.pack(anchor="w", pady=(self.s(6), 0))
        ttk.Checkbutton(match, text=self.t("opt_keep_sd"), variable=self.keep_var, style="Card.TCheckbutton", command=self.on_match_options).pack(anchor="w", pady=(self.s(6), 0))
        tk.Label(match, text=self.t("opt_keep_sd_hint"), bg=Theme.Card, fg=Theme.Muted, font=self.f_small, anchor="w").pack(anchor="w", padx=(self.s(24), 0))

        actions = tk.Frame(content, bg=Theme.PageBack)
        actions.pack(fill="x", pady=(self.s(16), 0))
        self.b_generate = FlatButton(actions, self.t("generate"), self.generate, kind="accent", font=self.f_bold, padx=self.s(26), pady=self.s(9))
        self.b_generate.pack(side="left")
        FlatButton(actions, self.t("open_out"), lambda: self.open_dir(self.out_dir()), pady=self.s(9)).pack(side="left", padx=(self.s(8), 0))
        FlatButton(actions, self.t("open_report"), lambda: self.open_dir(Path(self.report_var.get()), create=True), pady=self.s(9)).pack(side="left", padx=(self.s(8), 0))

        packs = self._section(content, self.t("sec_packs", limit=eng.PACK_LIMIT))
        self.pack_cells: dict[str, tuple[tk.Label, tk.Canvas]] = {}
        cols = 9
        for i, letter in enumerate(eng.PACK_LETTERS):
            cell = tk.Frame(packs, bg=Theme.Card)
            cell.grid(row=i // cols, column=i % cols, sticky="ew", padx=self.s(4), pady=self.s(5))
            packs.grid_columnconfigure(i % cols, weight=1, uniform="p")
            head = tk.Frame(cell, bg=Theme.Card)
            head.pack(fill="x")
            tk.Label(head, text=letter, bg=Theme.Card, fg=Theme.Text, font=self.f_bold).pack(side="left")
            count = tk.Label(head, text="0", bg=Theme.Card, fg=Theme.Muted, font=self.f_small)
            count.pack(side="right")
            bar = tk.Canvas(cell, height=self.s(5), bg="#e6e9ee", highlightthickness=0)
            bar.pack(fill="x", pady=(self.s(2), 0))
            self.pack_cells[letter] = (count, bar)
        self.pack_total = tk.Label(packs, text="", bg=Theme.Card, fg=Theme.Muted, font=self.f_small, anchor="w")
        self.pack_total.grid(row=3, column=0, columnspan=cols, sticky="w", padx=self.s(4), pady=(self.s(6), 0))
        tk.Frame(content, bg=Theme.PageBack, height=self.s(20)).pack(fill="x")
        self._update_variants_state()

    # ----- pagina: firmware -------------------------------------------------

    def _build_firmware_page(self, host: tk.Frame) -> None:
        page = self._page(host, "firmware", self.t("fw_title"), self.t("fw_sub"))
        content = tk.Frame(page, bg=Theme.PageBack)
        content.pack(fill="both", expand=True, padx=self.s(22))

        sec = self._section(content, self.t("fw_sec_choose"))
        sec.grid_columnconfigure(1, weight=1)
        label = dict(bg=Theme.Card, fg=Theme.Muted, anchor="w")
        tk.Label(sec, text=self.t("fw_lang"), **label).grid(row=0, column=0, sticky="w", padx=(0, self.s(16)))
        langs = tk.Frame(sec, bg=Theme.Card)
        langs.grid(row=0, column=1, sticky="w")
        for code in fwm.FIRMWARE_LANGS:
            ttk.Radiobutton(langs, text=self.t("fw_lang_" + code), value=code, variable=self.fw_lang, style="Card.TRadiobutton", command=self.on_fw_lang).pack(side="left", padx=(0, self.s(18)))
        tk.Label(sec, text=self.t("fw_version"), **label).grid(row=1, column=0, sticky="nw", pady=(self.s(12), 0))
        self.fw_info = tk.Label(sec, text="", bg=Theme.Card, fg=Theme.Text, anchor="w", justify="left")
        self.fw_info.grid(row=1, column=1, sticky="w", pady=(self.s(12), 0))
        tk.Label(sec, text=self.t("fw_card"), **label).grid(row=2, column=0, sticky="nw", pady=(self.s(8), 0))
        self.fw_card = tk.Label(sec, text="", bg=Theme.Card, fg=Theme.Text, anchor="w", justify="left")
        self.fw_card.grid(row=2, column=1, sticky="w", pady=(self.s(8), 0))
        self.fw_state = tk.Label(sec, text="", bg=Theme.Card, fg=Theme.Muted, font=self.f_small, anchor="w", justify="left")
        self.fw_state.grid(row=3, column=1, sticky="w")

        actions = tk.Frame(content, bg=Theme.PageBack)
        actions.pack(fill="x", pady=(self.s(16), 0))
        self.b_fw_install = FlatButton(actions, self.t("fw_install"), self.action_fw_install, kind="accent", font=self.f_bold, padx=self.s(26), pady=self.s(9))
        self.b_fw_install.pack(side="left")
        FlatButton(actions, self.t("open_out"), lambda: self.open_dir(self.out_dir()), pady=self.s(9)).pack(side="left", padx=(self.s(8), 0))
        FlatButton(actions, self.t("fw_check"), lambda: self.fw_load(force=True), pady=self.s(9)).pack(side="left", padx=(self.s(8), 0))
        FlatButton(actions, self.t("fw_open_page"), lambda: self.open_url(fwm.RELEASES_URL), pady=self.s(9)).pack(side="left", padx=(self.s(8), 0))

        steps = self._section(content, self.t("fw_sec_after"))
        lbl = tk.Label(steps, text=self.t("fw_steps"), bg=Theme.Card, fg=Theme.Text, justify="left", anchor="nw")
        lbl.pack(fill="x")
        lbl.bind("<Configure>", lambda e, l=lbl: l.configure(wraplength=max(200, e.width - self.s(8))))
        self._fw_refresh()

    def on_fw_lang(self) -> None:
        self.settings.set("fw_lang", self.fw_lang.get())
        self._fw_refresh()

    def _fw_selected(self) -> fwm.Firmware | None:
        return (self.fw_list or {}).get(self.fw_lang.get())

    def _fw_date(self, f: fwm.Firmware) -> str:
        y, m, d = (f.day.split("-") + ["", "", ""])[:3]
        return f.day if self.lang == "en" or not d else f"{d}/{m}/{y}"

    def fw_load(self, force: bool = False) -> None:
        """Consulta as releases do GitHub (uma vez por sessao, ou de novo com force)."""
        if self.fw_loading or (self.fw_list is not None and not force):
            self._fw_refresh()
            return
        self.fw_loading = True
        self._fw_refresh()

        def work() -> None:
            try:
                found, source = fwm.fetch_firmwares(eng.app_data_dir())
                self.post(done, found, source, None)
            except Exception as exc:  # noqa: BLE001
                self.post(done, None, "", exc)

        def done(found, source: str, error: Exception | None) -> None:
            self.fw_loading = False
            if found is None:
                self.fw_error = self._online_error_text(error) if error else ""
                self.log(self.fw_error, "error")
            else:
                self.fw_list, self.fw_source, self.fw_error = found, source, ""
                self.log(self.t("fw_list", n=len(found), source=self.t("online_src_" + source)))
            self._fw_refresh()

        threading.Thread(target=work, daemon=True).start()

    def _fw_refresh(self) -> None:
        if not hasattr(self, "fw_info"):
            return
        try:
            self.fw_info.winfo_exists()
        except tk.TclError:
            return
        f = self._fw_selected()
        if self.fw_loading:
            info, color = self.t("fw_loading"), Theme.Muted
        elif f is None:
            info, color = (self.fw_error, Theme.Error) if self.fw_error else (self.t("fw_missing_lang") if self.fw_list is not None else "", Theme.Muted)
        else:
            info = self.t("fw_info", file=f.file, kb=max(1, (f.size + 1023) // 1024), date=self._fw_date(f), title=f.title)
            if self.fw_source == "cache":
                info += "\n" + self.t("fw_from_cache")
            color = Theme.Text
        self.fw_info.configure(text=info, fg=color)
        sd = self.out_dir()
        sd_ok = sd is not None and sd.is_dir()
        self.fw_card.configure(text=str(sd) if sd_ok else self.t("fw_no_card"), fg=Theme.Text if sd_ok else Theme.Muted)
        state, scolor = "", Theme.Muted
        if f is not None and sd_ok:
            try:
                status = fwm.card_status(f, fwm.cached_path(f, eng.app_data_dir()), sd)
            except OSError:
                status = "missing"
            state = self.t("fw_state_" + status, file=f.file)
            scolor = {"same": Theme.Success, "different": Theme.Warning}.get(status, Theme.Muted)
        self.fw_state.configure(text=state, fg=scolor)
        self.b_fw_install.set_enabled(f is not None and sd_ok and not self.busy and not self.fw_loading)

    def action_fw_install(self) -> None:
        f = self._fw_selected()
        if f is None or not self._guard():
            return
        sd = self.out_dir()
        if sd is None or not sd.is_dir():
            messagebox.showwarning(APP_NAME, self.t("games_empty"))
            return
        if not messagebox.askyesno(APP_NAME, self.t("fw_confirm", file=f.file, dir=sd)):
            return
        self._set_busy(True)
        self.show_banner(self.t("fw_downloading", file=f.file), 0)

        def progress(done: int, total: int) -> None:
            self.post(self.show_banner, self.t("fw_downloading", file=f.file), round(done * 100 / total) if total else None)

        def work() -> None:
            try:
                local = fwm.download(f, eng.app_data_dir(), progress)
                self.post(self.show_banner, self.t("fw_copying"), None)
                self.post(done, fwm.install(local, sd, f.file), None)
            except Exception as exc:  # noqa: BLE001
                self.post(done, None, exc)

        def done(result: dict | None, error: Exception | None) -> None:
            self._set_busy(False)
            self.hide_banner()
            if result is None:
                text = self.t("fw_failed", detail=self._online_error_text(error) if error else "")
                self.log(text, "error")
                messagebox.showerror(APP_NAME, text)
                return
            self.log(self.t("fw_log", file=f.file, dir=sd, sha=result["sha256"][:12]), "ok")
            messagebox.showinfo(APP_NAME, self.t("fw_done_same" if result["status"] == "same" else "fw_done", file=f.file, dir=sd))

        threading.Thread(target=work, daemon=True).start()

    # ----- pagina: como funciona ------------------------------------------

    def _build_about_page(self, host: tk.Frame) -> None:
        page = self._page(host, "about", self.t("about_title"), self.t("about_sub"))
        body = tk.Frame(page, bg=Theme.PageBack)
        body.pack(fill="both", expand=True, padx=self.s(22))
        for text in (self.t("about_steps"), self.t("about_rules")):
            outer = tk.Frame(body, bg=Theme.Border)
            outer.pack(fill="x", pady=(self.s(8), self.s(4)))
            lbl = tk.Label(outer, text=text, bg=Theme.Card, fg=Theme.Text, justify="left", anchor="nw", padx=self.s(18), pady=self.s(14))
            lbl.pack(fill="x", padx=1, pady=1)
            lbl.bind("<Configure>", lambda e, l=lbl: l.configure(wraplength=max(200, e.width - self.s(40))))
        tk.Label(body, text=self.t("credits").upper(), bg=Theme.PageBack, fg=Theme.Muted, font=self.f_section, anchor="w").pack(fill="x", pady=(self.s(14), self.s(4)))
        tk.Label(body, text="Tavinho Games", bg=Theme.PageBack, fg=Theme.Text, font=self.f_bold, anchor="w").pack(fill="x")
        for name, url in LINKS:
            row = tk.Frame(body, bg=Theme.PageBack)
            row.pack(fill="x")
            tk.Label(row, text=f"{name}:", bg=Theme.PageBack, fg=Theme.Muted, width=10, anchor="w").pack(side="left")
            link = tk.Label(row, text=url, bg=Theme.PageBack, fg=Theme.Accent, cursor="hand2", font=tkfont.Font(family="Segoe UI", size=10, underline=True))
            link.pack(side="left")
            link.bind("<Button-1>", lambda _e, u=url: self.open_url(u))

    # ----- navegacao e idioma ---------------------------------------------

    def show_page(self, page: str) -> None:
        self.page = page
        self.pages[page].tkraise()
        for key, b in self.nav_buttons.items():
            b.set_active(key == page)
        self.settings.set("page", page)
        if page == "generate":
            self.refresh_packs()
        elif page == "firmware":
            self.fw_load()

    def set_language(self, code: str) -> None:
        if code == self.lang:
            return
        if self.busy:
            messagebox.showinfo(APP_NAME, self.t("busy"))
            return
        self.lang = code
        self.settings.set("language", code)
        self.build_ui()
        self._update_top_status()
        self.refresh_all()

    # ----- log e progresso -------------------------------------------------

    def log(self, text: str, level: str = "") -> None:
        self.log_buffer.append((level, text))
        del self.log_buffer[:-400]
        self._log_insert(text, level)

    def _log_insert(self, text: str, level: str) -> None:
        try:
            self.log_text.configure(state="normal")
            self.log_text.insert("end", text + "\n", (level,) if level else ())
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
        except tk.TclError:
            pass

    def clear_log(self) -> None:
        self.log_buffer.clear()
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def show_banner(self, text: str, percent: int | None) -> None:
        if not self.banner.winfo_ismapped():
            self.banner.pack(fill="x", after=self.banner_anchor)
        self.banner_text.configure(text=text)
        if percent is None:
            self.banner_bar.configure(mode="indeterminate")
            self.banner_bar.start(12)
            self.banner_pct.configure(text="")
        else:
            self.banner_bar.stop()
            self.banner_bar.configure(mode="determinate", value=percent)
            self.banner_pct.configure(text=f"{percent}%")

    def hide_banner(self) -> None:
        self.banner_bar.stop()
        self.banner.pack_forget()

    # ----- arquivos e pastas ----------------------------------------------

    def choose_dir(self, var: tk.StringVar, then: Callable[[], None]) -> None:
        current = var.get().strip()
        selected = filedialog.askdirectory(parent=self.root, initialdir=current if current and Path(current).exists() else str(Path.home()))
        if selected:
            var.set(str(Path(selected)))
            then()

    def open_dir(self, path: Path | None, create: bool = False) -> None:
        if path is None:
            return
        if create:
            path.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            messagebox.showwarning(APP_NAME, self.t("folder_missing", path=path))
            return
        open_path(path)

    def open_url(self, url: str) -> None:
        try:
            webbrowser.open(url)
        except Exception:
            messagebox.showerror(APP_NAME, self.t("open_link_error", url=url))

    # ----- varredura ---------------------------------------------------------

    def _startup(self) -> None:
        if not self.rom_root():
            for drive in removable_drives():
                if looks_like_everdrive(drive):
                    self.rom_var.set(drive)
                    self.log(self.t("sd_detected", drive=drive), "ok")
                    break
        self._sync_file_defaults()
        self.rescan()

    def _sync_file_defaults(self) -> None:
        """cover-map.csv (escolhas manuais) e cover-crops.json (recortes) ficam sempre na pasta das capas."""
        self.map_var.set(str(self._default_file(eng.MAP_FILE_NAME)))
        self.crop_var.set(str(self._default_file(eng.CROP_FILE_NAME)))

    def on_paths_changed(self) -> None:
        self.settings.set("rom_dir", self.rom_var.get().strip())
        self._sync_file_defaults()
        self.rescan()
        self._fw_refresh()

    def on_out_changed(self) -> None:
        self.settings.set("out_dir", self.out_var.get().strip())
        self.rescan()
        self._fw_refresh()

    def on_match_options(self) -> None:
        self.settings.set("relative", self.relative_var.get())
        self.settings.set("variants", self.variants_var.get())
        self.settings.set("keep_sd", self.keep_var.get())
        self._update_variants_state()
        self.lib.keep_sd = self.keep_var.get()
        eng.rematch(self.lib, self.relative_var.get(), self.variants_var.get())
        self.refresh_all()

    def _update_variants_state(self) -> None:
        try:
            self.variants_check.state(["!disabled"] if self.relative_var.get() else ["disabled"])
        except tk.TclError:
            pass

    def rescan(self) -> None:
        if self.busy:
            return
        self.scan_gen += 1
        gen = self.scan_gen
        rom, cover, out = self.rom_root(), self.cover_dir(), self.out_dir()
        map_path, crop_path = self.map_path(), self.crop_path()
        rel, var, keep = self.relative_var.get(), self.variants_var.get(), self.keep_var.get()
        self.show_banner(self.t("scanning"), None)
        self.top_status.configure(text="")

        def work() -> None:
            try:
                lib = eng.build_library(rom, cover, out, map_path, crop_path, rel, var, keep)
                self.post(self._scan_done, gen, lib, None)
            except Exception as exc:  # noqa: BLE001
                self.post(self._scan_done, gen, None, exc)

        threading.Thread(target=work, daemon=True).start()

    def _scan_done(self, gen: int, lib: eng.Library | None, error: Exception | None) -> None:
        if gen != self.scan_gen:
            return
        self.hide_banner()
        if error is not None or lib is None:
            self.log(str(error), "error")
            return
        previous = self.selected.rel if self.selected else None
        self.lib = lib
        self.selected = next((g for g in lib.games if g.rel == previous), None)
        self.log(self.t("scan_done", games=len(lib.games), images=len(lib.images)), "ok")
        if lib.sd_keys:
            self.log(self.t("scan_sd", n=len(lib.sd_keys)))
        if lib.map_errors:
            self.log(self.t("map_warning", n=len(lib.map_errors)), "warn")
            for err in lib.map_errors[:30]:
                self.log("  " + err, "warn")
        self._update_top_status()
        self.refresh_all()

    def _update_top_status(self) -> None:
        root = self.rom_root()
        ok = root is not None and looks_like_everdrive(str(root))
        self.top_status.configure(text="● EverDrive" if ok else "", fg=Theme.Success)

    # ----- listas ------------------------------------------------------------

    def refresh_all(self) -> None:
        self.refresh_games()
        self.refresh_packs()
        self.update_details()

    def _schedule_refresh(self) -> None:
        if self._refresh_after:
            self.root.after_cancel(self._refresh_after)
        self._refresh_after = self.root.after(180, self.refresh_games)

    def _source_text(self, g: eng.Game) -> str:
        if g.from_sd:
            return self.t("src_sd")
        return {"auto": self.t("src_auto"), "manual": self.t("src_manual"), "none": self.t("src_none")}.get(g.source, self.t("src_missing"))

    def _passes(self, g: eng.Game, mode: int, letter: str | None, words: list[str]) -> bool:
        if letter and g.letter != letter:
            return False
        if mode == 1 and not g.will_have_cover:
            return False
        if mode == 2 and g.will_have_cover:
            return False
        if mode == 3 and g.source not in ("manual", "none"):
            return False
        if mode == 4 and not (g.has_cover and not g.on_sd):
            return False
        if mode == 5 and not (g.on_sd and not g.will_have_cover):
            return False
        if mode == 6 and not g.on_sd:
            return False
        if words:
            name = g.rel.lower()
            if not all(w in name for w in words):
                return False
        return True

    def refresh_games(self) -> None:
        self._refresh_after = None
        tree = self.tree
        tree.delete(*tree.get_children())
        self.iid_game.clear()
        self.key_items["games"].clear()
        mode = max(0, self.filter_combo.current())
        letter_idx = self.letter_combo.current()
        letter = eng.PACK_LETTERS[letter_idx - 1] if letter_idx > 0 else None
        words = [w for w in self.search_var.get().lower().split() if w]
        select_iid = None
        for i, g in enumerate(self.lib.games):
            if not self._passes(g, mode, letter, words):
                continue
            iid = str(i)
            self.iid_game[iid] = g
            tags = ()
            if g.on_sd and not g.will_have_cover and g.supported:
                tags = ("lost",)
            elif not g.will_have_cover:
                tags = ("nocover",)
            key, loader = self._game_thumb(g)
            image = self._thumb(key, loader, "games", iid) if key else self.placeholder
            tree.insert("", "end", iid=iid, text="  " + g.stem, image=image, tags=tags,
                        values=(f"{g.letter}.PAK" if g.supported else "—", self._source_text(g), self.t("yes") if g.on_sd else self.t("no")))
            if self.selected is g:
                select_iid = iid
        if select_iid:
            tree.selection_set(select_iid)
            tree.see(select_iid)
        total = len(self.lib.games)
        with_cover = sum(1 for g in self.lib.games if g.will_have_cover)
        on_sd = sum(1 for g in self.lib.games if g.on_sd)
        if total == 0:
            self.games_sub.configure(text=self.t("games_empty"))
        else:
            self.games_sub.configure(text=self.t("games_sub", total=total, with_cover=with_cover, without=total - with_cover, sd=on_sd))

    def action_export_nocover(self) -> None:
        """Salva um .txt com o nome de cada jogo sem capa, um por linha (respeita a letra e a busca, nao o filtro)."""
        mode = FILTERS.index("filter_without")
        letter_idx = self.letter_combo.current()
        letter = eng.PACK_LETTERS[letter_idx - 1] if letter_idx > 0 else None
        words = [w for w in self.search_var.get().lower().split() if w]
        games = [g for g in self.lib.games if self._passes(g, mode, letter, words)]
        if not games:
            messagebox.showinfo(APP_NAME, self.t("export_empty"))
            return
        last = str(self.settings.get("export_dir", "") or "")
        initial = last if last and Path(last).is_dir() else str(Path.home() / "Documents")
        path = filedialog.asksaveasfilename(parent=self.root, title=self.t("export_nocover"), initialdir=initial,
                                            initialfile=self.t("export_file"), defaultextension=".txt", filetypes=[("TXT", "*.txt")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8", newline="\r\n") as fh:
                fh.write("".join(g.stem + "\n" for g in games))
        except OSError as exc:
            messagebox.showerror(APP_NAME, str(exc))
            return
        self.settings.set("export_dir", str(Path(path).parent))
        msg = self.t("export_done", n=len(games), path=path)
        self.log(msg.replace("\n", " "), "ok")
        messagebox.showinfo(APP_NAME, msg)

    def refresh_packs(self) -> None:
        if not hasattr(self, "pack_cells"):
            return
        counts = self.lib.pack_counts()
        for letter, (label, bar) in self.pack_cells.items():
            n = counts.get(letter, 0)
            over = n > eng.PACK_LIMIT
            label.configure(text=f"{n}/{eng.PACK_LIMIT}" if n else "0", fg=Theme.Error if over else (Theme.Text if n else Theme.Muted))
            bar.delete("all")
            bar.update_idletasks()
            width = max(1, bar.winfo_width())
            fill = min(1.0, n / eng.PACK_LIMIT)
            if n:
                bar.create_rectangle(0, 0, int(width * fill), self.s(6), fill=Theme.Error if over else Theme.Accent, width=0)
        total = sum(counts.values())
        packs = sum(1 for n in counts.values() if n)
        self.pack_total.configure(text=f"{total} / {packs} pack(s)")

    # ----- miniaturas --------------------------------------------------------

    def _image_thumb(self, path: Path):
        crop = eng.crop_for(self.lib, path)
        key = ("c", str(path), crop)

        def load() -> Image.Image:
            with Image.open(path) as im:
                im.draft("RGB", (self.tw * 4, self.th * 4))
                im = im.convert("RGB")
                return crop_image(im, crop).resize((self.tw, self.th), Image.Resampling.LANCZOS)

        return key, load

    def _game_thumb(self, g: eng.Game):
        if g.cover is not None:
            return self._image_thumb(g.cover)
        if g.on_sd:
            key = ("s", str(g.sd_pak), g.sd_offset)

            def load() -> Image.Image | None:
                img = eng.read_sd_cover(g)
                return img.resize((self.tw, self.th), Image.Resampling.LANCZOS) if img else None

            return key, load
        return None, None

    def _thumb(self, key, loader, tree_name: str, iid: str):
        self.key_items[tree_name][key].add(iid)
        photo = self.thumbs.get(key)
        if photo is not None:
            return photo
        if key not in self.thumb_pending:
            self.thumb_pending.add(key)
            self.thumb_pool.submit(self._load_thumb, key, loader)
        return self.placeholder

    def _load_thumb(self, key, loader) -> None:
        try:
            img = loader()
        except Exception:
            img = None
        self.post(self._thumb_ready, key, img)

    def _thumb_ready(self, key, img: Image.Image | None) -> None:
        self.thumb_pending.discard(key)
        photo = ImageTk.PhotoImage(img) if img is not None else self.placeholder
        self.thumbs[key] = photo
        for iid in self.key_items["games"].get(key, ()):
            if self.tree.exists(iid):
                self.tree.item(iid, image=photo)

    # ----- detalhes do jogo -------------------------------------------------

    def on_game_selected(self) -> None:
        sel = self.tree.selection()
        self.selected = self.iid_game.get(sel[0]) if sel else None
        self.update_details()

    def on_game_context(self, event) -> None:
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        self.tree.selection_set(iid)
        self.tree.focus(iid)
        self.on_game_selected()
        g = self.selected
        state_cover = "normal" if g and g.cover else "disabled"
        self.game_menu.entryconfigure(2, state=state_cover)
        self.game_menu.entryconfigure(4, state="normal" if g and g.source in ("manual", "none") else "disabled")
        self.game_menu.entryconfigure(6, state="normal" if self._can_write(g) else "disabled")
        self.game_menu.tk_popup(event.x_root, event.y_root)

    def set_view(self, mode: str) -> None:
        self.view_mode = mode
        self.settings.set("view", mode)
        self._update_seg()
        self._request_preview()

    def _update_seg(self) -> None:
        for mode, b in self.seg_buttons.items():
            b.set_active(mode == self.view_mode)

    def _update_detail_buttons(self) -> None:
        g = self.selected
        self.b_choose.set_enabled(g is not None and not self.busy)
        self.b_online.set_enabled(g is not None and not self.busy and not self.online_loading)
        self.b_online_bulk.set_enabled(not self.busy and not self.online_loading and bool(self.lib.games))
        self.b_local_bulk.set_enabled(not self.busy and bool(self.lib.games))
        self.b_delete_all.set_enabled(not self.busy)
        self.b_crop.set_enabled(g is not None and g.cover is not None and not self.busy)
        self.b_show.set_enabled(g is not None and g.cover is not None)
        self.b_auto.set_enabled(g is not None and g.source in ("manual", "none") and not self.busy)
        self.b_none.set_enabled(g is not None and g.source != "none" and not self.busy)
        self.b_write.set_enabled(self._can_write(g))

    def _can_write(self, g: eng.Game | None) -> bool:
        """Ha algo deste jogo para gravar no .PAK do cartao?"""
        if g is None or self.busy or not g.supported or self.out_dir() is None:
            return False
        if g.has_cover:
            return not g.on_sd or self.sd_same is False
        return g.on_sd and not g.will_have_cover

    def update_details(self) -> None:
        g = self.selected
        self._update_detail_buttons()
        if g is None:
            self.d_title.configure(text=self.t("no_selection"))
            for lbl in (self.d_path, self.d_cover, self.d_source, self.d_pack, self.d_sd):
                lbl.configure(text="")
            self.canvas.show_text("")
            return
        self.d_title.configure(text=g.stem)
        self.d_path.configure(text=g.rel)
        if g.cover is not None:
            self.d_cover.configure(text=self.t("info_cover", name=g.cover.name), fg=Theme.Text)
        elif g.from_sd:
            self.d_cover.configure(text=self.t("info_cover_sd", letter=g.letter), fg=Theme.Text)
        else:
            self.d_cover.configure(text=self.t("info_no_cover"), fg=Theme.Muted)
        source = ""
        if g.source == "auto":
            source = self.t("info_source_auto")
        elif g.source == "manual":
            source = self.t("info_source_manual", file=self.map_path().name)
        elif g.source == "none":
            source = self.t("info_source_none")
        elif g.from_sd:
            source = self.t("info_source_sd")
        if g.cover is not None and eng.crop_for(self.lib, g.cover) is not None:
            source += ("  " if source else "") + self.t("info_crop")
        self.d_source.configure(text=source)
        if g.supported:
            count = self.lib.pack_counts().get(g.letter, 0)
            self.d_pack.configure(text=self.t("info_pack", letter=g.letter, count=count, limit=eng.PACK_LIMIT), fg=Theme.Error if count > eng.PACK_LIMIT else Theme.Muted)
        else:
            self.d_pack.configure(text=self.t("info_unsupported"), fg=Theme.Warning)
        self._set_sd_status(None)
        self._request_preview()

    def _set_sd_status(self, same: bool | None) -> None:
        g = self.selected
        self.sd_same = same
        if g is None:
            return
        self.b_write.set_enabled(self._can_write(g))
        if g.has_cover and g.on_sd:
            if same is None:
                text, color = "…", Theme.Muted
            elif same:
                text, color = self.t("sd_same"), Theme.Success
            else:
                text, color = self.t("sd_diff"), Theme.AccentDark
        elif g.has_cover:
            text, color = self.t("sd_new"), Theme.AccentDark
        elif g.from_sd:
            text, color = self.t("sd_kept"), Theme.Success
        elif g.on_sd and g.supported:
            text, color = self.t("sd_lost"), Theme.Warning
        else:
            text, color = self.t("sd_none"), Theme.Muted
        self.d_sd.configure(text=text, fg=color)

    def _request_preview(self) -> None:
        if self.preview_after:
            self.root.after_cancel(self.preview_after)
        self.preview_after = self.root.after(90, self._start_preview)

    def _start_preview(self) -> None:
        self.preview_after = None
        g = self.selected
        self.preview_token += 1
        token = self.preview_token
        if g is None:
            self.canvas.show_text("")
            return
        mode = self.view_mode
        cover = g.cover
        crop = eng.crop_for(self.lib, cover) if cover else None
        from_sd = g.from_sd
        tag = self.t("ed_tag")
        self.preview_image = None
        self.canvas.show_text(self.t("loading") if mode == "ed" and cover is not None else "")

        def console_cover() -> Image.Image | None:
            """A capa que o console vai mostrar depois de gerar os .PAK."""
            if cover is not None:
                return self.cache.preview(cover, crop)
            if from_sd:
                return eng.read_sd_cover(g)
            return None

        def work() -> None:
            img = None
            same = None
            nearest = True
            try:
                if mode == "ed":
                    entries = menu.folder_entries(g.rom.parent)
                    names = [name for name, _is_dir in entries]
                    index = names.index(g.rom.name) if g.rom.name in names else 0
                    img = menu.render_menu(entries, index, console_cover() if g.supported else None, tag)
                elif cover is not None:
                    with Image.open(cover) as im:
                        img = im.convert("RGB")
                        img.thumbnail((1024, 1024))
                    nearest = False
                elif g.on_sd:
                    # Sem imagem na pasta: o original disponivel e a capa gravada no cartao.
                    img = eng.read_sd_cover(g)
            except Exception as exc:  # noqa: BLE001
                self.post(self.log, f"{cover.name if cover else g.stem}: {exc}", "error")
            try:
                if cover is not None and g.on_sd:
                    data = self.cache.scimg(cover, crop)
                    with open(g.sd_pak, "rb") as fh:  # type: ignore[arg-type]
                        fh.seek(g.sd_offset)
                        same = fh.read(g.sd_size) == data
            except Exception:
                same = None
            self.post(self._show_preview, token, img, same, nearest)

        self.pool.submit(work)

    def _show_preview(self, token: int, img: Image.Image | None, same: bool | None, nearest: bool) -> None:
        if token != self.preview_token:
            return
        self.preview_image = img
        self.preview_nearest = nearest
        self.canvas.show_image(img, nearest=nearest, empty_text=self.t("no_image"))
        self._set_sd_status(same)

    def open_zoom(self) -> None:
        g = self.selected
        if g is None or self.preview_image is None:
            return
        ZoomWindow(self, g.stem, self.preview_image, nearest=self.preview_nearest)

    # ----- acoes -------------------------------------------------------------

    def _guard(self) -> bool:
        if self.busy:
            messagebox.showinfo(APP_NAME, self.t("busy"))
            return False
        return True

    def _after_assignment(self) -> None:
        eng.rematch(self.lib, self.relative_var.get(), self.variants_var.get())
        self.refresh_all()

    def action_choose(self) -> None:
        g = self.selected
        if g is None or not self._guard():
            return

        def picked(path: Path) -> None:
            library = self.cover_dir()
            if path.parent.resolve() != library.resolve():
                try:
                    path = online.move_to_covers(path, library, copy=True)
                except OSError as exc:
                    messagebox.showerror(APP_NAME, str(exc))
                    return
                self.lib.images = eng.scan_images(library)
            eng.set_manual(self.lib, g, path, self.map_path())
            self.log(f"{g.stem}  ←  {path.name}", "ok")
            self._after_assignment()

        CoverPicker(self, g, picked)

    def action_crop(self) -> None:
        g = self.selected
        if g is None or g.cover is None or not self._guard():
            return
        self.open_crop(g.cover)

    def open_crop(self, cover: Path) -> None:
        def saved(crop: eng.Crop | None) -> None:
            eng.save_crop(self.crop_path(), cover, crop)
            self.lib.crops = eng.read_crops(self.crop_path())
            self.log(self.t("crop_saved" if crop else "crop_removed", name=cover.name), "ok")
            self.refresh_all()

        CropDialog(self, cover, eng.crop_for(self.lib, cover), saved)

    def action_auto(self) -> None:
        g = self.selected
        if g is None or not self._guard():
            return
        eng.clear_manual(self.lib, g, self.map_path())
        self._after_assignment()

    def action_none(self) -> None:
        g = self.selected
        if g is None or not self._guard():
            return
        eng.set_manual(self.lib, g, None, self.map_path())
        self.log(f"{g.stem}  ←  {self.t('src_none')}")
        self._after_assignment()

    # ----- geracao -----------------------------------------------------------

    def generate(self) -> None:
        if not self._guard():
            return
        out = self.out_dir()
        if out is None:
            messagebox.showwarning(APP_NAME, self.t("games_empty"))
            return
        plan = eng.plan_packs(self.lib)
        if plan.over_limit:
            lines = "\n".join(f"{k}.PAK: {v}" for k, v in plan.over_limit.items())
            messagebox.showerror(APP_NAME, self.t("over_limit", limit=eng.PACK_LIMIT, list=lines))
            return
        covers = sum(len(v) for v in plan.letters.values())
        stale = eng.stale_letters(plan, out)
        if covers == 0 and not stale:
            messagebox.showinfo(APP_NAME, self.t("nothing_to_do"))
            return
        if not self.rebuild_var.get():
            lib, cache = self.lib, self.cache
            self._run_update(lambda progress: eng.prepare_update(lib, out, cache, progress), out, single=None)
            return
        msg = self.t("gen_confirm", covers=covers, packs=len(plan.letters), dir=out)
        kept = sum(1 for games in plan.letters.values() for g in games if g.cover is None)
        if kept:
            msg += self.t("gen_confirm_kept", n=kept)
        lost = eng.lost_from_sd(self.lib)
        if lost:
            msg += self.t("gen_confirm_lost", n=len(lost))
        if stale:
            msg += self.t("gen_confirm_stale", letters=", ".join(f"{l}.PAK" for l in stale))
        if not messagebox.askokcancel(APP_NAME, msg, icon="warning" if (lost or stale) else "question"):
            return

        self.busy = True
        self.b_generate.set_enabled(False)
        self._update_detail_buttons()
        self.show_banner(self.t("converting", done=0, total=covers), 0)
        report_root = Path(self.report_var.get().strip() or (eng.app_data_dir() / "relatorios"))
        backup = self.backup_var.get()
        lib = self.lib

        def progress(phase: str, done: int, total: int) -> None:
            total = max(1, total)
            if phase == "convert":
                pct = round(done * 90 / total)
                text = self.t("converting", done=done, total=total)
            else:
                pct = 90 + round(done * 10 / total)
                text = self.t("packing", done=done, total=total)
            self.post(self.show_banner, text, pct)

        def work() -> None:
            try:
                report = eng.generate_packs(lib, out, report_root, self.cache, backup, progress, lambda t: self.post(self.log, t))
                self.post(self._generate_done, report, None)
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                self.post(self._generate_done, None, exc)

        self.log("—" * 40)
        threading.Thread(target=work, daemon=True).start()

    # ----- capas online -------------------------------------------------------

    def _online_error_text(self, exc: Exception) -> str:
        if isinstance(exc, online.OnlineError):
            return self.t(exc.code, detail=exc.detail)
        return str(exc)

    def with_online(self, then: Callable[[list], None]) -> None:
        """Busca a lista de capas online (uma vez por sessao) e chama `then` na thread da janela."""
        if self.online is not None:
            then(self.online)
            return
        if self.online_loading:
            return
        self.online_loading = True
        self._update_detail_buttons()
        self.show_banner(self.t("online_loading"), None)

        def work() -> None:
            try:
                covers, source = online.fetch_catalog(eng.app_data_dir())
                self.post(done, covers, source, None)
            except Exception as exc:  # noqa: BLE001
                self.post(done, None, "", exc)

        def done(covers, source: str, error: Exception | None) -> None:
            self.online_loading = False
            self.hide_banner()
            self._update_detail_buttons()
            if covers is None:
                text = self._online_error_text(error) if error else ""
                self.log(text, "error")
                messagebox.showerror(APP_NAME, text)
                return
            self.online, self.online_source = covers, source
            self.log(self.t("online_list", n=len(covers), source=self.t("online_src_" + source)))
            then(covers)

        threading.Thread(target=work, daemon=True).start()

    def action_online(self) -> None:
        g = self.selected
        if g is None or not self._guard():
            return
        self.with_online(lambda covers: self.selected is g and not self.busy and OnlineCoverPicker(self, g, covers, self.online_source, lambda c: self._apply_online(g, c)))

    def _apply_online(self, g: eng.Game, cover: online.OnlineCover) -> None:
        folder = self.cover_dir()
        self._set_busy(True)
        self.show_banner(self.t("online_downloading_one", name=cover.name), 0)

        def progress(done: int, total: int) -> None:
            self.post(self.show_banner, self.t("online_downloading_one", name=cover.name), round(done * 100 / total) if total else None)

        def work() -> None:
            try:
                cached = online.download(cover, eng.app_data_dir(), progress)
                dest = online.move_to_covers(cached, folder)
                self.post(self._online_done, [(g, cover)], {cover.name: dest}, [], True)
            except Exception as exc:  # noqa: BLE001
                self.post(self._online_done, [(g, cover)], {}, [(cover.name, self._online_error_text(exc))], True)

        threading.Thread(target=work, daemon=True).start()

    def action_online_bulk(self) -> None:
        if not self._guard() or not self.lib.games:
            return
        self.with_online(self._online_bulk_ready)

    def _online_bulk_ready(self, covers: list) -> None:
        if self.busy:
            return
        variants = self.relative_var.get() and self.variants_var.get()
        without = [g for g in self.lib.games if g.supported and not g.will_have_cover and g.source != "none"]
        pairs = []
        for g in without:
            c = online.best_match(g.stem, covers, variants)
            if c is not None:
                pairs.append((g, c))
        if not pairs:
            messagebox.showinfo(APP_NAME, self.t("online_bulk_none", n=len(without)))
            return
        unique = {c.name: c for _g, c in pairs}
        mb = sum(c.size for c in unique.values()) / 1e6
        lines = [f"{g.stem}  ←  {c.name}" for g, c in pairs[:10]]
        if len(pairs) > 10:
            lines.append(self.t("online_bulk_more", n=len(pairs) - 10))
        msg = self.t("online_bulk_confirm", n=len(pairs), without=len(without), mb=f"{mb:.1f}", list="\n".join(lines))
        if not messagebox.askokcancel(APP_NAME, msg):
            return
        folder = self.cover_dir()
        self._set_busy(True)
        todo = list(unique.values())
        self.show_banner(self.t("online_downloading", done=0, total=len(todo)), 0)
        self.log("—" * 40)

        def work() -> None:
            dests: dict[str, Path] = {}
            errors: list[tuple[str, str]] = []
            for i, c in enumerate(todo, start=1):
                try:
                    dests[c.name] = online.move_to_covers(online.download(c, eng.app_data_dir()), folder)
                except Exception as exc:  # noqa: BLE001
                    errors.append((c.name, self._online_error_text(exc)))
                    if isinstance(exc, online.OnlineError) and exc.code == "online_rate":
                        break
                self.post(self.show_banner, self.t("online_downloading", done=i, total=len(todo)), round(i * 100 / len(todo)))
            self.post(self._online_done, pairs, dests, errors, False)

        threading.Thread(target=work, daemon=True).start()

    # ----- capas locais --------------------------------------------------------

    def action_local_bulk(self) -> None:
        """Procura numa pasta do computador as capas dos jogos sem capa e copia para a ferramenta."""
        if not self._guard() or not self.lib.games:
            return
        last = str(self.settings.get("local_dir", "") or "")
        initial = last if last and Path(last).is_dir() else str(Path.home())
        chosen = filedialog.askdirectory(parent=self.root, title=self.t("local_choose"), initialdir=initial, mustexist=True)
        if not chosen:
            return
        folder = Path(chosen)
        self.settings.set("local_dir", str(folder))
        self._set_busy(True)
        self.show_banner(self.t("local_scanning", n=0), None)

        def work() -> None:
            try:
                found = online.scan_local(folder, progress=lambda n: self.post(self.show_banner, self.t("local_scanning", n=n), None))
                self.post(self._local_ready, folder, found, None)
            except Exception as exc:  # noqa: BLE001
                self.post(self._local_ready, folder, {}, exc)

        threading.Thread(target=work, daemon=True).start()

    def _local_ready(self, folder: Path, found: dict, error: Exception | None) -> None:
        self._set_busy(False)
        self.hide_banner()
        if error is not None:
            self.log(str(error), "error")
            messagebox.showerror(APP_NAME, str(error))
            return
        if not found:
            messagebox.showinfo(APP_NAME, self.t("local_no_images", folder=folder))
            return
        covers = [online.OnlineCover(name, 0) for name in sorted(found, key=str.casefold)]
        variants = self.relative_var.get() and self.variants_var.get()
        without = [g for g in self.lib.games if g.supported and not g.will_have_cover and g.source != "none"]
        pairs = []
        for g in without:
            c = online.best_match(g.stem, covers, variants)
            if c is not None:
                pairs.append((g, c))
        if not pairs:
            messagebox.showinfo(APP_NAME, self.t("local_none", images=len(found), folder=folder, n=len(without)))
            return
        lines = [f"{g.stem}  ←  {c.name}" for g, c in pairs[:10]]
        if len(pairs) > 10:
            lines.append(self.t("online_bulk_more", n=len(pairs) - 10))
        msg = self.t("local_confirm", n=len(pairs), without=len(without), folder=folder, list="\n".join(lines))
        if not messagebox.askokcancel(APP_NAME, msg):
            return
        library = self.cover_dir()
        todo = sorted({c.name for _g, c in pairs})
        self._set_busy(True)
        self.show_banner(self.t("local_copying", done=0, total=len(todo)), 0)
        self.log("—" * 40)

        def work() -> None:
            dests: dict[str, Path] = {}
            errors: list[tuple[str, str]] = []
            for i, name in enumerate(todo, start=1):
                try:
                    dests[name] = online.move_to_covers(found[name], library, copy=True)
                except Exception as exc:  # noqa: BLE001
                    errors.append((name, str(exc)))
                self.post(self.show_banner, self.t("local_copying", done=i, total=len(todo)), round(i * 100 / len(todo)))
            self.post(self._online_done, pairs, dests, errors, False, True)

        threading.Thread(target=work, daemon=True).start()

    def _online_done(self, pairs: list, dests: dict, errors: list, single: bool, local: bool = False) -> None:
        self._set_busy(False)
        self.hide_banner()
        for name, text in errors:
            self.log(f"{name}: {text}", "error")
        lib = self.lib
        if dests:
            lib.images = eng.scan_images(lib.cover_dir)
            eng.rematch(lib, self.relative_var.get(), self.variants_var.get())
            by_rel = {g.rel: g for g in lib.games}
            for g, c in pairs:
                dest = dests.get(c.name)
                game = by_rel.get(g.rel)
                if dest is None or game is None:
                    continue
                # Escolha feita aqui fica gravada, mesmo que o nome nao case sozinho.
                if single or game.cover != dest:
                    eng.set_manual(lib, game, dest, self.map_path())
                self.log(self.t("local_saved" if local else "online_saved", game=game.stem, name=dest.name), "ok")
            eng.rematch(lib, self.relative_var.get(), self.variants_var.get())
            self.refresh_all()
        if single:
            if errors:
                messagebox.showerror(APP_NAME, errors[0][1])
            return
        done = sum(1 for _g, c in pairs if c.name in dests)
        msg = self.t("local_done" if local else "online_bulk_done", n=done)
        if errors:
            msg += "\n\n" + self.t("online_bulk_errors", n=len(errors))
        self.log(msg.replace("\n\n", " "), "ok" if not errors else "warn")
        messagebox.showinfo(APP_NAME, msg)

    # ----- atualizacao incremental --------------------------------------------

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        self.b_generate.set_enabled(not busy)
        self._update_detail_buttons()
        self._fw_refresh()

    def action_delete_all(self) -> None:
        """Apaga todos os .PAK do destino: o EverDrive fica sem nenhuma capa."""
        if not self._guard():
            return
        out = self.out_dir()
        if out is None:
            messagebox.showwarning(APP_NAME, self.t("games_empty"))
            return
        paks = [out / f"{letter}.PAK" for letter in eng.PACK_LETTERS if (out / f"{letter}.PAK").is_file()]
        if not paks:
            messagebox.showinfo(APP_NAME, self.t("delete_none", dir=out))
            return
        covers = sum(len(eng.read_pack_index(p) or []) for p in paks)
        backup = self.backup_var.get()
        msg = self.t("delete_confirm", files=len(paks), covers=covers, dir=out) + self.t("delete_backup" if backup else "delete_no_undo")
        if not messagebox.askyesno(APP_NAME, msg, icon="warning", default="no"):
            return
        report_root = Path(self.report_var.get().strip() or (eng.app_data_dir() / "relatorios"))
        try:
            result = eng.delete_packs(out, report_root, backup)
        except OSError as exc:
            self.log(str(exc), "error")
            messagebox.showerror(APP_NAME, str(exc))
        else:
            self.log("—" * 40)
            self.log(self.t("delete_done", files=len(result["deleted"]), dir=out), "ok")
            if result["backup_dir"]:
                self.log(self.t("delete_backup_log", path=result["backup_dir"]))
        self.lib.sd_keys = eng.read_sd_packs(out)
        eng.rematch(self.lib, self.relative_var.get(), self.variants_var.get())
        self.refresh_all()

    def action_write(self) -> None:
        """Grava so a capa do jogo selecionado no .PAK dele."""
        g = self.selected
        if g is None or not self._guard() or not self._can_write(g):
            return
        out = self.out_dir()
        if out is None:
            return
        key = "write_confirm" if g.has_cover else "write_confirm_remove"
        if not messagebox.askokcancel(APP_NAME, self.t(key, name=g.stem, letter=g.letter, dir=out)):
            return
        lib, cache = self.lib, self.cache
        self._run_update(lambda _progress: eng.prepare_games(lib, [g], out, cache), out, single=g)

    def _run_update(self, prepare: Callable, out: Path, single: eng.Game | None) -> None:
        self._set_busy(True)
        self.show_banner(self.t("upd_checking", done=0, total=1), 0)

        def progress(_phase: str, done: int, total: int) -> None:
            self.post(self.show_banner, self.t("upd_checking", done=done, total=max(1, total)), round(done * 100 / max(1, total)))

        def work() -> None:
            try:
                changes, failures = prepare(progress)
                self.post(self._update_prepared, changes, failures, out, single, None)
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                self.post(self._update_prepared, [], [], out, single, exc)

        self.log("—" * 40)
        threading.Thread(target=work, daemon=True).start()

    def _update_prepared(self, changes: list, failures: list, out: Path, single: eng.Game | None, error: Exception | None) -> None:
        self.hide_banner()
        for f in failures:
            self.log(f"{f['image']}: {f['error']}", "error")
        if error is not None:
            self._set_busy(False)
            text = str(error)
            if text.startswith("over_limit:"):
                text = self.t("over_limit", limit=eng.PACK_LIMIT, list=text.split(":", 1)[1].replace(",", "\n").replace("=", ".PAK: "))
                messagebox.showerror(APP_NAME, text)
            else:
                self.log(text, "error")
                messagebox.showerror(APP_NAME, self.t("gen_error", error=error))
            return
        if not changes:
            self._set_busy(False)
            self.log(self.t("upd_none"), "ok")
            if single is None:
                messagebox.showinfo(APP_NAME, self.t("upd_none"))
            return
        if single is None:
            lines = []
            for ch in changes:
                parts = []
                if ch.fresh:
                    parts.append(self.t("upd_fresh"))
                if ch.added:
                    parts.append(self.t("upd_added", n=len(ch.added)))
                if ch.replaced:
                    parts.append(self.t("upd_replaced", n=len(ch.replaced)))
                if ch.removed:
                    parts.append(self.t("upd_removed", n=len(ch.removed)))
                lines.append(f"{ch.letter}.PAK: " + ", ".join(parts))
            removed = sum(len(ch.removed) for ch in changes)
            msg = self.t("upd_confirm", dir=out, list="\n".join(lines))
            if not messagebox.askokcancel(APP_NAME, msg, icon="warning" if removed else "question"):
                self._set_busy(False)
                return
        report_root = Path(self.report_var.get().strip() or (eng.app_data_dir() / "relatorios"))
        backup = self.backup_var.get()
        self.show_banner(self.t("upd_writing", done=0, total=len(changes)), 0)

        def progress(_phase: str, done: int, total: int) -> None:
            self.post(self.show_banner, self.t("upd_writing", done=done, total=max(1, total)), round(done * 100 / max(1, total)))

        def work() -> None:
            try:
                report = eng.apply_update(changes, report_root, backup, progress, lambda t: self.post(self.log, t))
                self.post(self._update_done, report, single, None)
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                self.post(self._update_done, None, single, exc)

        threading.Thread(target=work, daemon=True).start()

    def _update_done(self, report: dict | None, single: eng.Game | None, error: Exception | None) -> None:
        self._set_busy(False)
        self.hide_banner()
        self.lib.sd_keys = eng.read_sd_packs(self.out_dir())
        eng.rematch(self.lib, self.relative_var.get(), self.variants_var.get())
        self.refresh_all()
        if error is not None or report is None:
            self.log(str(error), "error")
            messagebox.showerror(APP_NAME, self.t("gen_error", error=error))
            return
        packs = len(report["packs"])
        if single is not None:
            self.log(self.t("write_done", name=single.stem, letter=single.letter), "ok")
        else:
            msg = self.t("upd_done", added=report["added_count"], replaced=report["replaced_count"], removed=report["removed_count"], packs=packs)
            self.log(msg, "ok")
        if report["unused_bytes"]:
            self.log(self.t("upd_unused", kb=round(report["unused_bytes"] / 1024)))
        self.log(self.t("gen_done_log", path=report["run_dir"]))
        if single is None:
            messagebox.showinfo(APP_NAME, msg)

    def _generate_done(self, report: dict | None, error: Exception | None) -> None:
        self.busy = False
        self.b_generate.set_enabled(True)
        self.hide_banner()
        if error is not None or report is None:
            self.log(str(error), "error")
            messagebox.showerror(APP_NAME, self.t("gen_error", error=error))
            self._update_detail_buttons()
            return
        packs = [p for p in report["packs"] if p["count"]]
        covers = sum(p["count"] for p in packs)
        self.log(self.t("gen_done", covers=covers, packs=len(packs)), "ok")
        self.log(self.t("gen_done_log", path=report["run_dir"]))
        for f in report.get("failures", []):
            self.log(f"{f['image']}: {f['error']}", "error")
        out = self.out_dir()
        self.lib.sd_keys = eng.read_sd_packs(out)
        eng.rematch(self.lib, self.relative_var.get(), self.variants_var.get())
        self.refresh_all()
        messagebox.showinfo(APP_NAME, self.t("gen_done", covers=covers, packs=len(packs)))


# ---------------------------------------------------------------------------
# Dialogos


class Dialog(tk.Toplevel):
    def __init__(self, app: App, title: str, size: tuple[int, int]) -> None:
        super().__init__(app.root)
        self.app = app
        self.title(title)
        self.configure(bg=Theme.PageBack)
        self.transient(app.root)
        w = min(app.s(size[0]), self.winfo_screenwidth() - 40)
        h = min(app.s(size[1]), self.winfo_screenheight() - 90)
        x = max(0, app.root.winfo_rootx() + (app.root.winfo_width() - w) // 2)
        y = max(0, app.root.winfo_rooty() + (app.root.winfo_height() - h) // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(app.s(size[0] * 0.8), app.s(size[1] * 0.8))
        try:
            self.iconbitmap(str(resource_path("app.ico")))
        except tk.TclError:
            pass
        self.bind("<Escape>", lambda _e: self.destroy())
        self.after(10, self._take_focus)

    def _take_focus(self) -> None:
        try:
            self.grab_set()
            self.focus_force()
        except tk.TclError:
            pass


class ZoomWindow(Dialog):
    """Previa ampliada, com opcao de salvar como PNG."""

    def __init__(self, app: App, name: str, img: Image.Image, nearest: bool) -> None:
        super().__init__(app, app.t("zoom_title", name=name), (1000, 760))
        self.img, self.nearest, self.name = img, nearest, name
        bar = tk.Frame(self, bg=Theme.PageBack)
        bar.pack(side="bottom", fill="x", padx=app.s(14), pady=app.s(12))
        FlatButton(bar, app.t("save_png"), self.save, kind="accent", font=app.f_bold).pack(side="right")
        tk.Label(bar, text=f"{img.width}x{img.height}", bg=Theme.PageBack, fg=Theme.Muted, font=app.f_small).pack(side="left")
        canvas = PreviewCanvas(self, app.s(640), app.s(448))
        canvas.pack(fill="both", expand=True, padx=app.s(14), pady=(app.s(14), 0))
        canvas.show_image(img, nearest=nearest)

    def save(self) -> None:
        safe = "".join(c if c.isalnum() or c in " -_()." else "_" for c in self.name).strip() or "preview"
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".png", initialfile=safe + ".png", filetypes=[("PNG", "*.png")])
        if not path:
            return
        out = self.img
        if self.nearest:
            out = out.resize((out.width * 3, out.height * 3), Image.Resampling.NEAREST)
        try:
            out.save(path)
        except OSError as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self)
            return
        self.app.log(self.app.t("saved_png", path=path), "ok")


class CoverPicker(Dialog):
    def __init__(self, app: App, game: eng.Game, on_pick: Callable[[Path], None]) -> None:
        super().__init__(app, app.t("picker_title", game=game.stem), (900, 640))
        self.game = game
        self.on_pick = on_pick
        self.current: Path | None = None
        self.photo = None
        self.iids: dict[str, Path] = {}
        self.suggested = eng.suggest_covers(app.lib, game)
        s = app.s

        tk.Label(self, text=app.t("picker_hint"), bg=Theme.PageBack, fg=Theme.Muted, anchor="w").pack(fill="x", padx=s(18), pady=(s(14), s(6)))
        bar = tk.Frame(self, bg=Theme.PageBack)
        bar.pack(fill="x", padx=s(18))
        tk.Label(bar, text=app.t("search"), bg=Theme.PageBack, fg=Theme.Muted).pack(side="left")
        self.search = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.search, width=40)
        entry.pack(side="left", padx=(s(6), 0))
        entry.focus_set()
        self.search.trace_add("write", lambda *_: self.refresh())

        body = tk.Frame(self, bg=Theme.PageBack)
        body.pack(fill="both", expand=True, padx=s(18), pady=s(10))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)
        frame = tk.Frame(body, bg=Theme.Border)
        frame.grid(row=0, column=0, sticky="nsew")
        inner = tk.Frame(frame, bg=Theme.Card)
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        self.tree = ttk.Treeview(inner, show="tree", selectmode="browse")
        sb = ttk.Scrollbar(inner, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.tag_configure("suggest", foreground=Theme.AccentDark)
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.on_select())
        self.tree.bind("<Double-1>", lambda e: self.tree.identify_row(e.y) and self.use())

        side = tk.Frame(body, bg=Theme.PageBack)
        side.grid(row=0, column=1, sticky="ns", padx=(s(14), 0))
        self.canvas = PreviewCanvas(side, app.cw, app.ch)
        self.canvas.pack()
        tk.Label(side, text=app.t("view_md"), bg=Theme.PageBack, fg=Theme.Muted, font=app.f_small).pack(pady=(s(4), 0))
        self.name = tk.Label(side, text="", bg=Theme.PageBack, fg=Theme.Text, wraplength=app.cw, justify="left")
        self.name.pack(fill="x", pady=(s(6), 0))

        buttons = tk.Frame(self, bg=Theme.PageBack)
        buttons.pack(fill="x", padx=s(18), pady=(0, s(16)))
        self.b_use = FlatButton(buttons, app.t("use_cover"), self.use, kind="accent", font=app.f_bold)
        self.b_use.pack(side="right")
        FlatButton(buttons, app.t("cancel"), self.destroy).pack(side="right", padx=(0, s(8)))
        FlatButton(buttons, app.t("browse_file"), self.browse).pack(side="left")
        self.refresh()

    def refresh(self) -> None:
        app = self.app
        self.tree.delete(*self.tree.get_children())
        self.iids.clear()
        words = [w for w in self.search.get().lower().split() if w]
        if words:
            items = [p for p in app.lib.images if all(w in p.name.lower() for w in words)]
            suggested = set()
        else:
            suggested = set(self.suggested)
            items = self.suggested + [p for p in app.lib.images if p not in suggested]
        first = None
        for i, path in enumerate(items[:2000]):
            iid = f"p{i}"
            self.iids[iid] = path
            key, loader = app._image_thumb(path)
            photo = app.thumbs.get(key)
            if photo is None:
                photo = app.placeholder
                self._load(key, loader, iid)
            self.tree.insert("", "end", iid=iid, text="  " + path.name, image=photo, tags=("suggest",) if path in suggested else ())
            if first is None:
                first = iid
            if path == self.game.cover:
                first = iid
        if first:
            self.tree.selection_set(first)
            self.tree.see(first)
        else:
            self.on_select()

    def _load(self, key, loader, iid: str) -> None:
        def work() -> None:
            try:
                img = loader()
            except Exception:
                img = None
            self.app.post(done, img)

        def done(img) -> None:
            if img is not None and key not in self.app.thumbs:
                self.app.thumbs[key] = ImageTk.PhotoImage(img)
            photo = self.app.thumbs.get(key)
            if photo is not None and self.winfo_exists() and self.tree.exists(iid) and self.iids.get(iid):
                self.tree.item(iid, image=photo)

        self.app.thumb_pool.submit(work)

    def on_select(self) -> None:
        sel = self.tree.selection()
        self.current = self.iids.get(sel[0]) if sel else None
        self.b_use.set_enabled(self.current is not None)
        self.name.configure(text=self.current.name if self.current else "")
        self.show(self.current)

    def show(self, path: Path | None) -> None:
        app = self.app
        if path is None:
            self.canvas.show_text("")
            return
        self.canvas.show_text(app.t("loading"))
        crop = eng.crop_for(app.lib, path)

        def work() -> None:
            try:
                img = app.cache.preview(path, crop)
            except Exception:
                img = None
            app.post(self._shown, path, img)

        app.pool.submit(work)

    def _shown(self, path: Path, img) -> None:
        if not self.winfo_exists() or path != self.current:
            return
        self.canvas.show_image(img, nearest=True, empty_text=self.app.t("no_image"))

    def browse(self) -> None:
        initial = self.app.cover_dir() or Path.home()
        selected = filedialog.askopenfilename(parent=self, initialdir=str(initial), filetypes=[("PNG / JPG", "*.png *.jpg *.jpeg"), ("*", "*.*")])
        if selected:
            self.current = Path(selected)
            self.use()

    def use(self) -> None:
        if self.current is None:
            return
        path = self.current
        self.destroy()
        self.on_pick(path)


class OnlineCoverPicker(Dialog):
    """Lista as capas do GitHub, com busca e previa ja convertida."""

    def __init__(self, app: App, game: eng.Game, covers: list, source: str, on_pick: Callable[[online.OnlineCover], None]) -> None:
        super().__init__(app, app.t("online_title", game=game.stem), (900, 640))
        self.game, self.covers, self.on_pick = game, covers, on_pick
        self.best = online.best_match(game.stem, covers, True)
        self.current: online.OnlineCover | None = self.best
        self.iids: dict[str, online.OnlineCover] = {}
        self.token = 0
        self.after_id: str | None = None
        s = app.s

        hint = app.t("online_hint", n=len(covers), source=app.t("online_src_" + source)) + " " + app.t("online_found" if self.best else "online_not_exact")
        tk.Label(self, text=hint, bg=Theme.PageBack, fg=Theme.Muted, anchor="w", justify="left", wraplength=s(840)).pack(fill="x", padx=s(18), pady=(s(14), s(6)))
        bar = tk.Frame(self, bg=Theme.PageBack)
        bar.pack(fill="x", padx=s(18))
        tk.Label(bar, text=app.t("search"), bg=Theme.PageBack, fg=Theme.Muted).pack(side="left")
        self.search = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.search, width=40)
        entry.pack(side="left", padx=(s(6), 0))
        entry.focus_set()
        entry.bind("<Down>", lambda _e: self.tree.focus_set())
        self.search.trace_add("write", lambda *_: self.refresh())

        body = tk.Frame(self, bg=Theme.PageBack)
        body.pack(fill="both", expand=True, padx=s(18), pady=s(10))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)
        frame = tk.Frame(body, bg=Theme.Border)
        frame.grid(row=0, column=0, sticky="nsew")
        inner = tk.Frame(frame, bg=Theme.Card)
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        self.tree = ttk.Treeview(inner, show="tree", selectmode="browse")
        sb = ttk.Scrollbar(inner, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.tag_configure("suggest", foreground=Theme.AccentDark, font=app.f_bold)
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.on_select())
        self.tree.bind("<Double-1>", lambda e: self.tree.identify_row(e.y) and self.use())
        self.bind("<Return>", lambda _e: self.use())

        side = tk.Frame(body, bg=Theme.PageBack)
        side.grid(row=0, column=1, sticky="ns", padx=(s(14), 0))
        self.canvas = PreviewCanvas(side, app.cw, app.ch)
        self.canvas.pack()
        tk.Label(side, text=app.t("view_md"), bg=Theme.PageBack, fg=Theme.Muted, font=app.f_small).pack(pady=(s(4), 0))
        self.name = tk.Label(side, text="", bg=Theme.PageBack, fg=Theme.Text, wraplength=app.cw, justify="left")
        self.name.pack(fill="x", pady=(s(6), 0))

        buttons = tk.Frame(self, bg=Theme.PageBack)
        buttons.pack(fill="x", padx=s(18), pady=(0, s(16)))
        self.b_use = FlatButton(buttons, app.t("online_use"), self.use, kind="accent", font=app.f_bold)
        self.b_use.pack(side="right")
        FlatButton(buttons, app.t("cancel"), self.destroy).pack(side="right", padx=(0, s(8)))
        FlatButton(buttons, app.t("online_open_page"), lambda: webbrowser.open(online.PAGE_URL)).pack(side="left")
        self.refresh()

    def refresh(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self.iids.clear()
        query = self.search.get().strip()
        if query:
            items = [c for c in self.covers if online.matches_search(c, query)]
        else:
            items = ([self.best] if self.best else []) + [c for c in self.covers if c is not self.best]
        select = None
        for i, c in enumerate(items):
            iid = f"o{i}"
            self.iids[iid] = c
            suggest = not query and c is self.best
            self.tree.insert("", "end", iid=iid, text="  " + c.title + (self.app.t("online_suggest") if suggest else ""), tags=("suggest",) if suggest else ())
            if c is self.current:
                select = iid
        if select is None and query and items:
            select = "o0"
        if select:
            self.tree.selection_set(select)
            self.tree.see(select)
        else:
            self.current = None
            self.on_select()

    def on_select(self) -> None:
        sel = self.tree.selection()
        c = self.iids.get(sel[0]) if sel else None
        if c is not None:
            self.current = c
        self.b_use.set_enabled(c is not None)
        self.name.configure(text=f"{c.name}\n{c.size / 1e6:.1f} MB" if c else "")
        if self.after_id:
            self.after_cancel(self.after_id)
        self.token += 1
        if c is None:
            self.canvas.show_text("")
            return
        self.canvas.show_text(self.app.t("online_preview_loading"))
        # Espera o cursor parar antes de baixar a previa.
        self.after_id = self.after(350, lambda t=self.token, cover=c: self._preview(t, cover))

    def _preview(self, token: int, cover: online.OnlineCover) -> None:
        self.after_id = None
        app = self.app

        def work() -> None:
            img, error = None, None
            try:
                path = online.download(cover, eng.app_data_dir(), stop=lambda: token != self.token)
                img = app.cache.preview(path, None)
            except InterruptedError:
                return
            except Exception as exc:  # noqa: BLE001
                error = app._online_error_text(exc)
            app.post(self._shown, token, img, error)

        app.pool.submit(work)

    def _shown(self, token: int, img, error: str | None) -> None:
        if not self.winfo_exists() or token != self.token:
            return
        if error:
            self.canvas.show_text(error)
        else:
            self.canvas.show_image(img, nearest=True, empty_text=self.app.t("no_image"))

    def use(self) -> None:
        sel = self.tree.selection()
        cover = self.iids.get(sel[0]) if sel else None
        if cover is None:
            return
        self.destroy()
        self.on_pick(cover)


class CropDialog(Dialog):
    def __init__(self, app: App, cover: Path, crop: eng.Crop | None, on_save: Callable[[eng.Crop | None], None]) -> None:
        super().__init__(app, app.t("crop_title", name=cover.name), (980, 660))
        self.cover = cover
        self.on_save = on_save
        with Image.open(cover) as im:
            self.source = im.convert("RGB")
        self.is_auto = crop is None
        self.crop: eng.Crop = crop or eng.auto_crop(self.source.width, self.source.height)
        self.scale_view = 1.0
        self.offset = (0, 0)
        self.drag = (0.0, 0.0)
        self.dragging = False
        self.photo = None
        self.md_photo = None
        self.preview_after = None
        self.preview_token = 0
        s = app.s

        tk.Label(self, text=app.t("crop_hint"), bg=Theme.PageBack, fg=Theme.Muted, anchor="w").pack(fill="x", padx=s(18), pady=(s(14), s(8)))
        body = tk.Frame(self, bg=Theme.PageBack)
        body.pack(fill="both", expand=True, padx=s(18))
        self.canvas = tk.Canvas(body, bg="#202226", highlightthickness=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        side = tk.Frame(body, bg=Theme.PageBack)
        side.pack(side="left", fill="y", padx=(s(14), 0))
        self.md = PreviewCanvas(side, app.cw, app.ch)
        self.md.pack()
        tk.Label(side, text=app.t("crop_preview"), bg=Theme.PageBack, fg=Theme.Muted, font=app.f_small).pack(pady=(s(4), 0))

        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<MouseWheel>", lambda e: self.zoom(0.92 if e.delta > 0 else 1.08))
        self.canvas.bind("<Configure>", lambda _e: self.redraw())

        buttons = tk.Frame(self, bg=Theme.PageBack)
        buttons.pack(fill="x", padx=s(18), pady=s(14))
        FlatButton(buttons, app.t("zoom_in"), lambda: self.zoom(0.88)).pack(side="left")
        FlatButton(buttons, app.t("zoom_out"), lambda: self.zoom(1.14)).pack(side="left", padx=(s(6), 0))
        FlatButton(buttons, app.t("crop_reset"), self.reset).pack(side="left", padx=(s(6), 0))
        FlatButton(buttons, app.t("crop_save"), self.save, kind="accent", font=app.f_bold).pack(side="right")
        FlatButton(buttons, app.t("cancel"), self.destroy).pack(side="right", padx=(0, s(8)))
        self.schedule_preview()

    def redraw(self) -> None:
        self.canvas.delete("all")
        w, h = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
        scale = min(w / self.source.width, h / self.source.height)
        dw, dh = max(1, round(self.source.width * scale)), max(1, round(self.source.height * scale))
        self.scale_view = scale
        self.offset = ((w - dw) // 2, (h - dh) // 2)
        self.photo = ImageTk.PhotoImage(self.source.resize((dw, dh), Image.Resampling.BILINEAR))
        self.canvas.create_image(self.offset[0], self.offset[1], anchor="nw", image=self.photo)
        l, t, r, b = self.box()
        # escurece o que fica fora do recorte
        ox, oy = self.offset
        for rect in ((ox, oy, ox + dw, t), (ox, b, ox + dw, oy + dh), (ox, t, l, b), (r, t, ox + dw, b)):
            self.canvas.create_rectangle(*rect, fill="#000000", stipple="gray50", width=0)
        self.canvas.create_rectangle(l, t, r, b, outline="#ffd400", width=3)

    def box(self) -> tuple[float, float, float, float]:
        ox, oy = self.offset
        l, t, r, b = self.crop
        sw, sh = self.source.width * self.scale_view, self.source.height * self.scale_view
        return ox + l * sw, oy + t * sh, ox + r * sw, oy + b * sh

    def to_norm(self, x: float, y: float) -> tuple[float, float]:
        ox, oy = self.offset
        nx = (x - ox) / (self.source.width * self.scale_view)
        ny = (y - oy) / (self.source.height * self.scale_view)
        return max(0.0, min(1.0, nx)), max(0.0, min(1.0, ny))

    def on_press(self, e) -> None:
        l, t, r, b = self.box()
        cx, cy = self.to_norm(e.x, e.y)
        bl, bt, br, bb = self.crop
        if l <= e.x <= r and t <= e.y <= b:
            self.drag = ((bl + br) / 2 - cx, (bt + bb) / 2 - cy)
        else:
            self.drag = (0.0, 0.0)
            self.set_center(cx, cy)
        self.dragging = True

    def on_drag(self, e) -> None:
        if self.dragging:
            cx, cy = self.to_norm(e.x, e.y)
            self.set_center(cx + self.drag[0], cy + self.drag[1])

    def on_release(self, _e) -> None:
        self.dragging = False
        self.schedule_preview()

    def set_center(self, cx: float, cy: float) -> None:
        l, t, r, b = self.crop
        w, h = r - l, b - t
        cx = max(w / 2, min(1 - w / 2, cx))
        cy = max(h / 2, min(1 - h / 2, cy))
        self.crop = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
        self.is_auto = False
        self.redraw()

    def zoom(self, factor: float) -> None:
        l, t, r, b = self.crop
        cx, cy = (l + r) / 2, (t + b) / 2
        w = min(1.0, max(0.08, (r - l) * factor))
        h = min(1.0, max(0.08, (b - t) * factor))
        if w >= 1.0 or h >= 1.0:
            self.reset()
            return
        self.crop = (0, 0, w, h)
        self.set_center(cx, cy)
        self.schedule_preview()

    def reset(self) -> None:
        self.crop = eng.auto_crop(self.source.width, self.source.height)
        self.is_auto = True
        self.redraw()
        self.schedule_preview()

    def current_crop(self) -> eng.Crop | None:
        return None if self.is_auto else tuple(round(float(v), 6) for v in self.crop)  # type: ignore[return-value]

    def schedule_preview(self) -> None:
        if self.preview_after:
            self.after_cancel(self.preview_after)
        self.preview_after = self.after(250, self.start_preview)

    def start_preview(self) -> None:
        self.preview_after = None
        self.preview_token += 1
        token = self.preview_token
        crop = self.current_crop()
        app = self.app

        def work() -> None:
            try:
                img = app.cache.preview(self.cover, crop)
            except Exception:
                img = None
            app.post(self.show_preview, token, img)

        app.pool.submit(work)

    def show_preview(self, token: int, img) -> None:
        if token != self.preview_token or not self.winfo_exists() or img is None:
            return
        self.md.show_image(img, nearest=True)

    def save(self) -> None:
        crop = self.current_crop()
        self.destroy()
        self.on_save(crop)


# ---------------------------------------------------------------------------


def main() -> int:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TavinhoGames.EDMDCoverTools")
    except Exception:
        pass
    root = tk.Tk()
    try:
        root.iconbitmap(default=str(resource_path("app.ico")))
    except tk.TclError:
        pass
    scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    w, h = min(int(1320 * scale), sw - 40), min(int(860 * scale), sh - 90)
    root.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 2 - 20)}")
    root.minsize(min(int(1000 * scale), w), min(int(620 * scale), h))
    app = App(root)
    if app.settings.get("zoomed", True):
        try:
            root.state("zoomed")
        except tk.TclError:
            pass

    def on_close() -> None:
        try:
            app.settings.set("zoomed", root.state() == "zoomed")
        finally:
            root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
