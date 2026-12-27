"""Core engine: catalog loading, source resolution, folder scanning and downloads.

Uses only the Python standard library so it runs anywhere Python 3.9+ runs.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import struct
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Callable, Optional

APP_NAME = "Latest Version Software Downloader"
APP_VERSION = "1.0"
USER_AGENT = f"LatestVersionSoftwareDownloader/{APP_VERSION}"
OTHER_SYSTEM = "Skipped (other system)"
STATE_FILE = ".offline-updater-state.json"
LIST_BASENAME = "SOFTWARE_LIST"
CHUNK = 256 * 1024
TIMEOUT = 30

PLATFORMS = {
    "windows-x64": "Windows x64",
    "windows-arm64": "Windows ARM64",
    "macos-arm64": "macOS Apple Silicon",
    "linux-x64": "Linux x64",
    "linux-arm64": "Linux ARM64",
    "os-x64": "Linux OS images x64",
    "os-arm64": "Linux OS images ARM64",
}
OS_PLATFORMS = ("os-x64", "os-arm64")       # whole operating systems, not programs


def current_systems(systems: list) -> list:
    """Raspberry Pi images had a system of their own at first; now they belong to the ARM64 images."""
    return list(dict.fromkeys("os-arm64" if p == "raspberry-pi" else p for p in systems))


# Files the scanner should never treat as software.
IGNORED_SUFFIXES = (".part", ".part.json", ".tmp", ".crdownload")
IGNORED_NAMES = {n.lower() for n in (STATE_FILE, LIST_BASENAME + ".html", LIST_BASENAME + ".md",
                 "desktop.ini", "thumbs.db", ".ds_store")}


# --------------------------------------------------------------------------- #
# Platform / config helpers
# --------------------------------------------------------------------------- #
def use_system_certificates() -> None:
    """A packaged app looks for HTTPS certificates where the build computer kept them, which is a
    different place on other Linux distributions and on Macs. Point it at this computer's own list."""
    if sys.platform.startswith("win") or not getattr(sys, "frozen", False) or os.environ.get("SSL_CERT_FILE"):
        return
    for path in ("/etc/ssl/certs/ca-certificates.crt",      # Debian, Ubuntu, Mint, Arch, CachyOS
                 "/etc/pki/tls/certs/ca-bundle.crt",        # Fedora, RHEL
                 "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem",
                 "/etc/ssl/ca-bundle.pem",                  # openSUSE
                 "/etc/ssl/cert.pem"):                      # macOS, Alpine
        if os.path.isfile(path):
            os.environ["SSL_CERT_FILE"] = path
            return


def current_platform() -> str:
    system = platform.system().lower()
    machine = (os.environ.get("PROCESSOR_ARCHITEW6432") or platform.machine()).lower()
    arch = "arm64" if machine in ("arm64", "aarch64", "armv8", "armv8l") else "x64"
    if system.startswith("win"):
        return f"windows-{arch}"
    if system == "darwin":
        return f"macos-{arch}"
    return f"linux-{arch}"


def config_dir() -> str:
    """Settings folder. Settings saved under the app's earlier name are copied over once."""
    path, old = _config_path("LatestVersionSoftwareDownloader"), _config_path("OfflineInstallerUpdater")
    if not os.path.isdir(path) and os.path.isdir(old):
        try:
            shutil.copytree(old, path)
        except (OSError, shutil.Error):
            pass
    os.makedirs(path, exist_ok=True)
    return path


def _config_path(name: str) -> str:
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, name)
    if sys.platform == "darwin":
        return os.path.expanduser(f"~/Library/Application Support/{name}")
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, name)


def default_folder() -> str:
    if sys.platform.startswith("win"):
        return r"C:\Files\Software"
    return os.path.expanduser("~/Software")


DEFAULT_CONFIG = {
    "folder": default_folder(),
    "platforms": [current_platform()],
    "tracked": [],          # catalog ids the user explicitly wants kept
    "untracked": [],        # catalog ids the user explicitly unticked
    "beta": [],             # catalog ids that also get the beta/experimental build
    "subfolders": {},       # subfolder name -> systems it holds; all other subfolders are left alone
    "os_folder": "",        # optional separate folder for operating system images
    "sort": ["", False],    # column the table is sorted by ("" = standard order), reversed?
    "delete_old": True,
    "github_token": "",
}


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(os.path.join(config_dir(), "config.json"), encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    if isinstance(cfg["platforms"], list):
        cfg["platforms"] = current_systems(cfg["platforms"])
    if isinstance(cfg["subfolders"], dict):
        cfg["subfolders"] = {n: current_systems(s) if isinstance(s, list) else s for n, s in cfg["subfolders"].items()}
    return cfg


def save_config(cfg: dict) -> None:
    path = os.path.join(config_dir(), "config.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def resource_path(name: str) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), name)


def user_catalog_path() -> str:
    return os.path.join(config_dir(), "catalog.custom.json")


# --------------------------------------------------------------------------- #
# Catalog
# --------------------------------------------------------------------------- #
@dataclass
class Target:
    platforms: list
    spec: dict
    pattern: re.Pattern          # matches local filenames that belong to this target
    channel: str = "stable"      # "stable" or "beta"
    older: Optional[re.Pattern] = None      # names that only older versions had

    @property
    def key(self) -> str:
        return ",".join(self.platforms) + (":beta" if self.channel == "beta" else "")


@dataclass
class Entry:
    id: str
    name: str
    description: str
    category: str = ""
    homepage: str = ""
    offline: bool = True
    note: str = ""
    install: str = ""
    license: str = ""            # "open-source", "freeware" or "commercial"
    license_label: str = ""      # optional display override
    targets: list = field(default_factory=list)
    beta_targets: list = field(default_factory=list)
    extra_match: list = field(default_factory=list)
    names: list = field(default_factory=list)      # short names that also make a file name clear

    @property
    def label(self) -> str:
        """The program's name as it is put in front of unclear file names."""
        return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", re.sub(r"\s*\(.*?\)", "", self.name)).strip(" .")

    def saved_name(self, filename: str, version: str = "") -> str:
        """imager_2.1.0.exe -> "Raspberry Pi Imager - imager_2.1.0.exe", googlechrome.dmg ->
        "googlechrome-159.0.8154.113.dmg"; names that are clear already stay as they are."""
        filename = with_version(filename, version)

        def letters(text):
            return re.sub(r"[\W_]", "", text.lower())
        if not self.label or any(n and letters(n) in letters(filename) for n in (self.label, *self.names)):
            return filename
        return f"{self.label} - {filename}"

    def original_name(self, filename: str) -> str:
        start = f"{self.label} - "
        return filename[len(start):] if self.label and filename.lower().startswith(start.lower()) else filename

    @property
    def has_beta(self) -> bool:
        return bool(self.beta_targets) and not self.paid and self.offline

    @property
    def paid(self) -> bool:
        """Commercial software is recognised and listed, but never downloaded or deleted."""
        return self.license == "commercial"

    @property
    def open_source_text(self) -> str:
        if self.license_label:
            return self.license_label
        return {"open-source": "Yes", "freeware": "No (free)", "commercial": "No (paid)"}.get(self.license, "Unknown")

    def matches_name(self, name: str) -> bool:
        return (any(t.pattern.search(name) for t in self.targets + self.beta_targets)
                or any(rx.search(name) for rx in self.extra_match))

    def matches(self, filename: str) -> Optional[Target]:
        """Return the target a local file belongs to (or a dummy for extra matches)."""
        filename = self.original_name(filename)
        for name in dict.fromkeys((filename, without_version(filename))):
            for t in self.targets + self.beta_targets:
                if t.pattern.search(name):
                    return t
        for t in self.targets:
            if t.older and t.older.search(filename):
                return t
        for rx in self.extra_match:
            if rx.search(filename):
                return Target([], {}, rx)
        return None


def _compile(rx: str) -> re.Pattern:
    return re.compile(rx, re.IGNORECASE)


def _entry_from_dict(d: dict) -> Entry:
    targets, betas = [], []
    for t in d.get("targets", []):
        local_rx = t.get("file") or t.get("asset")
        if not local_rx:
            raise ValueError(f"{d['id']}: each target needs 'asset' or 'file'")
        targets.append(Target(current_systems(t["platforms"]), t, _compile(local_rx),
                              older=_compile(t["older"]) if t.get("older") else None))
        if "beta" in t:
            # The beta build: same source as stable, with any fields the "beta" object overrides.
            spec = {k: v for k, v in t.items() if k != "beta"}
            spec.update(t["beta"] or {})
            spec["_stable_asset"] = t.get("asset", "")
            brx = spec.get("file") or spec.get("asset")
            betas.append(Target(current_systems(t["platforms"]), spec, _compile(brx), "beta"))
    return Entry(
        id=d["id"], name=d["name"], description=d.get("description", ""),
        category=d.get("category", ""), homepage=d.get("homepage", ""),
        offline=d.get("offline", True), note=d.get("note", ""),
        install=d.get("install", ""), license=d.get("license", ""),
        license_label=d.get("license_label", ""), targets=targets, beta_targets=betas,
        extra_match=[_compile(x) for x in d.get("match", [])], names=list(d.get("names", [])),
    )


def load_catalog() -> tuple[list, list]:
    """Return (entries, warnings). Custom entries override built-ins with the same id."""
    warnings = []
    with open(resource_path("catalog.json"), encoding="utf-8") as f:
        raw = json.load(f)["software"]
    merged = {d["id"]: d for d in raw}
    up = user_catalog_path()
    if os.path.exists(up):
        try:
            with open(up, encoding="utf-8") as f:
                for d in json.load(f).get("software", []):
                    merged[d["id"]] = d
        except (OSError, ValueError, KeyError) as e:
            warnings.append(f"Custom catalog ignored ({up}): {e}")
    entries = []
    for d in merged.values():
        try:
            entries.append(_entry_from_dict(d))
        except (KeyError, ValueError, re.error) as e:
            warnings.append(f"Catalog entry skipped: {e}")
    entries.sort(key=lambda e: e.name.lower())
    return entries, warnings


def ensure_user_catalog() -> str:
    path = user_catalog_path()
    if not os.path.exists(path):
        example = {
            "_help": "Add your own software here. Same format as the built-in catalog "
                     "(see README). Entries with the same id override built-in ones.",
            "software": [],
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(example, f, indent=2)
    return path


# --------------------------------------------------------------------------- #
# Folder scan + state
# --------------------------------------------------------------------------- #
@dataclass
class LocalFile:
    name: str
    path: str
    size: int
    mtime: float
    entry: Optional[Entry] = None
    target: Optional[Target] = None
    set_aside: bool = False          # an "(older ...)" copy this app kept
    plain: str = ""                  # the file name as its maker published it
    sub: str = ""                    # the chosen subfolder it is in, "" for the main folder

    @property
    def folder(self) -> str:
        return os.path.dirname(self.path)

    @property
    def rel(self) -> str:
        return os.path.join(self.sub, self.name) if self.sub else self.name


# Folders shared over the network. Windows can give wrong answers about single files and folders
# there (seen with a drive shared by a Mac): for 10 seconds it repeats the answer it gave for another
# path, so a folder looks like a file ("The directory name is invalid") or the other way round.
# Opening a folder and listing it through that handle does give true answers, so on network drives
# everything below is looked up in such a listing.
@dataclass
class Item:
    name: str
    is_dir: bool
    size: int
    mtime: float
    link: bool = False


def on_network(path: str) -> bool:
    if os.name != "nt":
        return False
    drive = os.path.splitdrive(os.path.abspath(path))[0]
    if drive.startswith("\\\\"):
        return True
    import ctypes
    return ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(drive + "\\")) == 4       # DRIVE_REMOTE


def _list_by_handle(folder: str) -> list:
    import ctypes
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    k.CreateFileW.restype = w.HANDLE
    k.GetFileInformationByHandleEx.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
    k.CloseHandle.argtypes = [w.HANDLE]

    def error():
        ex = ctypes.WinError(ctypes.get_last_error())
        return OSError(ex.errno, ex.strerror, folder, ex.winerror)
    # list only, shared with everyone, must exist, FILE_FLAG_BACKUP_SEMANTICS (needed for folders)
    handle = k.CreateFileW(os.path.abspath(folder), 1, 7, None, 3, 0x02000000, None)
    if handle in (None, w.HANDLE(-1).value):
        raise error()
    items, head = [], struct.Struct("<IIqqqqqqIII")
    try:
        buf = ctypes.create_string_buffer(65536)
        while k.GetFileInformationByHandleEx(handle, 14, buf, len(buf)):        # FileFullDirectoryInfo
            raw, at = buf.raw, 0
            while True:
                step, _, _, _, written, _, size, _, attributes, length, _ = head.unpack_from(raw, at)
                name = raw[at + head.size:at + head.size + length].decode("utf-16-le", "surrogatepass")
                if name not in (".", ".."):
                    items.append(Item(name, bool(attributes & 0x10), size, written / 1e7 - 11644473600,
                                      bool(attributes & 0x400)))
                if not step:
                    break
                at += step
        if ctypes.get_last_error() != 18:           # ERROR_NO_MORE_FILES: the normal end
            raise error()
    finally:
        k.CloseHandle(handle)
    return items


def list_folder(folder: str) -> list:
    """Everything in a folder, sorted by name. Raises OSError if it can't be read."""
    if on_network(folder):
        items = _list_by_handle(folder)
    else:
        items = []
        with os.scandir(folder) as entries:
            for e in entries:
                try:
                    st = e.stat()
                except OSError:             # a broken link, or gone since
                    continue
                items.append(Item(e.name, e.is_dir(), st.st_size, st.st_mtime, e.is_symlink()))
    return sorted(items, key=lambda i: i.name.lower())


def folder_exists(path: str) -> bool:
    if not on_network(path):
        return os.path.isdir(path)
    try:
        list_folder(path)
        return True
    except OSError:
        return False


def file_info(path: str) -> Optional[Item]:
    """The file's size and date, or None if there is no such file."""
    if on_network(path):
        folder, name = os.path.split(path)
        try:
            return next((i for i in list_folder(folder) if i.name.lower() == name.lower() and not i.is_dir), None)
        except FileNotFoundError:
            return None
    if not os.path.isfile(path):
        return None
    st = os.stat(path)
    return Item(os.path.basename(path), False, st.st_size, st.st_mtime)


def list_files(folder: str) -> list:
    out = []
    for i in list_folder(folder) if folder_exists(folder) else ():
        low = i.name.lower()
        if not (i.is_dir or i.name.startswith(".") or low in IGNORED_NAMES or low.endswith(IGNORED_SUFFIXES)):
            out.append(LocalFile(i.name, os.path.join(folder, i.name), i.size, i.mtime))
    return out


# Some programs always use the same file name. When older versions are kept, the previous copy is
# renamed, e.g. "googlechrome (older 2026-12-26).dmg", instead of being overwritten.
OLDER_RX = re.compile(r" \(older ([^()]*)\)(?=\.[^ ()]*$|$)")


def older_name(folder: str, name: str, version: str) -> str:
    stem, ext = split_ext(name)
    label = re.sub(r"[^\w.+-]", "_", version)
    new, n = f"{stem} (older {label}){ext}", 2
    while file_info(os.path.join(folder, new)):
        new, n = f"{stem} (older {label} {n}){ext}", n + 1
    return new


def scan(folder: str, entries: list) -> list:
    files = list_files(folder)
    for lf in files:
        plain = OLDER_RX.sub("", lf.name)
        lf.set_aside, lf.plain = plain != lf.name, plain
        for e in entries:
            t = e.matches(plain)
            if t is not None:
                lf.entry, lf.target, lf.plain = e, t, e.original_name(plain)
                break
    return files


def chosen_subfolders(cfg: dict, entries: list) -> dict:
    """Other folders the user asked the app to look after: name -> set of systems. Never paid software.
    The operating systems folder may be anywhere: it is listed by its full path, which os.path.join()
    leaves as it is, or by its name when it is a subfolder of the main folder."""
    out, chosen = {}, cfg.get("subfolders")
    for name, systems in (chosen.items() if isinstance(chosen, dict) else ()):
        systems = {p for p in systems if p in PLATFORMS} if isinstance(systems, list) else set()
        if (systems and name == os.path.basename(name) and name not in ("", ".", "..")
                and folder_exists(os.path.join(cfg["folder"], name))
                and not any(e.paid and e.matches_name(name) for e in entries)):
            out[name] = systems
    path = os_folder(cfg)
    if path and folder_exists(path):
        def same(a, b):
            return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))
        if not same(path, cfg["folder"]):
            if same(os.path.dirname(path), cfg["folder"]):
                path = next((n for n in out if same(os.path.join(cfg["folder"], n), path)), os.path.basename(path))
            # First, so that images go here even if a subfolder is ticked for them too.
            out = {path: out.pop(path, set()) | set(OS_PLATFORMS), **out}
    return out


def os_folder(cfg: dict) -> str:
    path = cfg.get("os_folder")
    return os.path.normpath(path) if isinstance(path, str) and os.path.isabs(path) else ""


def scan_all(folder: str, entries: list, subs) -> list:
    """The files in the main folder and directly inside the chosen subfolders."""
    files = scan(folder, entries)
    for name in subs:
        inside = scan(os.path.join(folder, name), entries)
        for lf in inside:
            lf.sub = name
        files += inside
    return files


def guess_systems(name: str) -> list:
    """Which systems a subfolder is probably for, going by its name ("Mac Software", "Windows ARM64")."""
    words = set(re.findall(r"[a-z]+\d*", name.lower().replace("x86_64", "x64")))
    arm = bool(words & {"arm", "arm64", "aarch64", "snapdragon"})
    x64 = bool(words & {"x64", "x86", "amd64", "intel"})
    if words & {"raspberry", "raspberrypi", "raspios", "rpi"}:
        return ["os-arm64"]
    if words & {"iso", "isos"} or {"operating", "systems"} <= words or {"operating", "system"} <= words:
        return list(OS_PLATFORMS)
    if words & {"mac", "macos", "macosx", "osx", "macs", "apple"}:
        system, arm = "macos", arm or "silicon" in words
    elif words & {"linux", "ubuntu", "debian", "fedora", "mint", "cachyos"}:
        system = "linux"
    elif words & {"windows", "win", "win10", "win11"}:
        system, x64 = "windows", x64 or not arm      # plain "Windows" nearly always means x64
    else:
        return []
    found = [f"{system}-{a}" for a, on in (("x64", x64 or not arm), ("arm64", arm or not x64)) if on]
    return [p for p in found if p in PLATFORMS]           # Intel Macs are not supported


@dataclass
class SubFolder:
    name: str
    path: str
    size: int
    files: int
    entry: Optional[Entry] = None    # e.g. a "SOLIDWORKS 2025" folder recognised as commercial


def folder_size(path: str) -> tuple[int, int]:
    total, count, todo = 0, 0, [path]
    while todo:
        here = todo.pop()
        try:
            for i in list_folder(here):
                if not i.is_dir:
                    total, count = total + i.size, count + 1
                elif not i.link:
                    todo.append(os.path.join(here, i.name))
        except OSError:
            pass
    return total, count


def list_subfolders(folder: str, entries: list, with_size: bool = True) -> list:
    """All subfolders, for the lists. Only those in chosen_subfolders() are ever looked into."""
    out = []
    for item in list_folder(folder) if folder_exists(folder) else ():
        name, path = item.name, os.path.join(folder, item.name)
        if not item.is_dir:
            continue
        size, count = folder_size(path) if with_size else (0, 0)
        entry = next((e for e in entries if e.matches_name(name)), None)
        out.append(SubFolder(name, path, size, count, entry))
    return out


def load_state(folder: str) -> dict:
    try:
        with open(os.path.join(folder, STATE_FILE), encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError):
        return {}
    # In the earliest builds, Mac installers that run on every Mac were recorded for Intel Macs as well.
    # Raspberry Pi images were recorded as a system of their own.
    return {k.replace("macos-x64,macos-arm64", "macos-arm64").replace("raspberry-pi", "os-arm64"): v
            for k, v in state.items()}


def save_state(folder: str, state: dict) -> None:
    tmp = os.path.join(folder, STATE_FILE + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, os.path.join(folder, STATE_FILE))


# --------------------------------------------------------------------------- #
# HTTP + source resolution
# --------------------------------------------------------------------------- #
class UpdateError(Exception):
    pass


class Cancelled(Exception):
    pass


@dataclass
class Resolved:
    url: str
    filename: str
    version: str
    fingerprint: str            # changes whenever the upstream file changes
    size: int = 0
    sha256: str = ""


def _request(url: str, method: str = "GET", headers: Optional[dict] = None):
    h = {"User-Agent": USER_AGENT}
    h.update(headers or {})
    return urllib.request.Request(url, method=method, headers=h)


def _open(url: str, method="GET", headers=None, timeout=TIMEOUT):
    return urllib.request.urlopen(_request(url, method, headers), timeout=timeout)


def _read_json(url: str, headers=None):
    with _open(url, headers=headers) as r:
        return json.loads(r.read().decode("utf-8"))


VERSION_RX = re.compile(r"(\d+(?:[._]\d+)+(?:(?:a|b|rc)\d+|[-.](?:alpha|beta|rc|insider)(?:[.-]?\d+)?)?)", re.I)


def guess_version(text: str) -> str:
    m = VERSION_RX.search(text or "")
    return m.group(1) if m else ""


def with_version(filename: str, version: str) -> str:
    """Put the version in front of the extension, unless the name shows a version already."""
    def digits(text):
        return re.sub(r"\D", "", text)
    version = re.sub(r"[^\w.\-]", "", version)
    plain = re.sub(r"x86[_-]64", "", filename, flags=re.I)
    if not digits(version) or guess_version(plain) or digits(version) in digits(plain):
        return filename
    stem, ext = split_ext(filename)
    return f"{stem}-{version}{ext}"


def without_version(filename: str) -> str:
    """googlechrome-159.0.8154.113.dmg -> googlechrome.dmg"""
    rx = re.compile(r"-\d+(?:\.\d+)+(?:-(?:alpha|beta|rc|insider)[.\d]*)?$", re.I)
    if rx.search(filename):                 # a Linux program without an extension
        return rx.sub("", filename)
    stem, ext = split_ext(filename)
    return rx.sub("", stem) + ext


def split_ext(name: str) -> tuple[str, str]:
    for ext in (".tar.xz", ".tar.gz", ".tar.bz2", ".tar.zst", ".7z.exe"):
        if name.lower().endswith(ext):
            return name[: -len(ext)], name[-len(ext):]
    return os.path.splitext(name)


def _filename_from_headers(headers, final_url: str) -> str:
    cd = headers.get("Content-Disposition", "") or ""
    m = re.search(r"filename\*=UTF-8''([^;]+)", cd, re.I) or re.search(r'filename="?([^";]+)"?', cd, re.I)
    if m:
        return os.path.basename(urllib.parse.unquote(m.group(1).strip()))
    return os.path.basename(urllib.parse.unquote(urllib.parse.urlparse(final_url).path))


def _gh_answers_path() -> str:
    return os.path.join(config_dir(), "github-answers.json")


def _load_gh_answers() -> dict:
    """GitHub's recent answers: {address: [time, answer]}."""
    try:
        with open(_gh_answers_path(), encoding="utf-8") as f:
            data = json.load(f)
        return {u: v for u, v in data.items() if isinstance(v, list) and len(v) == 2 and isinstance(v[0], (int, float))}
    except (OSError, ValueError, AttributeError):
        return {}


def _save_gh_answer(url: str, data) -> None:
    now = time.time()
    answers = {u: v for u, v in _load_gh_answers().items() if 0 <= now - v[0] < 86400}
    answers[url] = [now, data]
    path = _gh_answers_path()
    try:
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(answers, f)
        os.replace(path + ".tmp", path)
    except OSError:
        pass                            # only saves lookups, so not worth failing for


def _gh_trim(rel: dict) -> dict:
    """Only the parts of a release that are used here."""
    out = {k: rel.get(k) for k in ("tag_name", "draft", "prerelease")}
    out["assets"] = [{k: a.get(k) for k in ("id", "name", "size", "digest", "updated_at", "browser_download_url")}
                     for a in rel.get("assets", [])]
    return out


class Resolver:
    def __init__(self, github_token: str = ""):
        self.token = github_token or os.environ.get("GITHUB_TOKEN", "")
        self._gh_cache: dict = {}

    def resolve(self, target: Target) -> Optional[Resolved]:
        """Latest build for a target. For a beta target, None means no beta newer than stable."""
        kind = target.spec.get("type", "github")
        if kind == "github" and target.channel == "beta":
            res = self._github_beta(target)
            if res is None:
                return None
        elif kind == "github":
            res = self._github(target)
        elif kind == "direct":
            res = self._direct(target)
        elif kind == "html-index":
            res = self._html_index(target)
        elif kind == "fedora":
            res = self._fedora(target)
        else:
            raise UpdateError(f"Unknown source type '{kind}'")
        rename = target.spec.get("rename")
        if rename:
            stem, ext = split_ext(res.filename)
            res.filename = rename.format(stem=stem, ext=ext, version=res.version)
        if not target.pattern.search(res.filename):
            raise UpdateError(f"Downloaded name '{res.filename}' does not match the target's "
                              f"file pattern; catalog entry needs fixing")
        return res

    # -- GitHub releases ---------------------------------------------------- #
    def _gh_get(self, url: str):
        if url in self._gh_cache:
            return self._gh_cache[url]
        saved = _load_gh_answers().get(url)
        if saved and 0 <= time.time() - saved[0] < 3600:    # GitHub only allows 60 lookups an hour
            self._gh_cache[url] = saved[1]
            return saved[1]
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        try:
            data = _read_json(url, headers)
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                if saved and 0 <= time.time() - saved[0] < 86400:
                    self._gh_cache[url] = saved[1]
                    return saved[1]
                raise UpdateError("GitHub API rate limit reached (60 requests/hour without a "
                                  "token). Add a GitHub token in Settings or try later.") from e
            raise
        data = [_gh_trim(x) for x in data] if isinstance(data, list) else _gh_trim(data)
        self._gh_cache[url] = data
        _save_gh_answer(url, data)
        return data

    def _github(self, target: Target) -> Resolved:
        spec = target.spec
        repo = spec["repo"]
        asset_rx = _compile(spec["asset"])
        tag_rx = _compile(spec["tag"]) if spec.get("tag") else None
        def candidates():
            # "latest" usually has the asset: 1 API call. Only fall back to the list if not.
            if not tag_rx:
                try:
                    yield self._gh_get(f"https://api.github.com/repos/{repo}/releases/latest")
                except urllib.error.HTTPError as e:
                    if e.code != 404:
                        raise
            yield from self._gh_get(f"https://api.github.com/repos/{repo}/releases?per_page=30")

        for rel in candidates():
            if rel.get("draft") or rel.get("prerelease"):
                continue
            if tag_rx and not tag_rx.search(rel.get("tag_name", "")):
                continue
            for a in rel.get("assets", []):
                if asset_rx.search(a["name"]):
                    digest = a.get("digest") or ""
                    sha = digest.split(":", 1)[1] if digest.startswith("sha256:") else ""
                    tag = rel.get("tag_name", "")
                    version = guess_version(tag) or guess_version(a["name"]) or tag
                    return Resolved(a["browser_download_url"], a["name"], version,
                                    f"{tag}|{a.get('id')}|{a.get('updated_at')}",
                                    int(a.get("size") or 0), sha)
        raise UpdateError(f"No release asset matching /{spec['asset']}/ in {repo}")

    def _github_beta(self, target: Target) -> Optional[Resolved]:
        """Newest pre-release build, picked by asset name. Release flags alone are not trusted
        (some projects mislabel them), so: walk releases newest first; a beta-named asset wins;
        reaching a proper stable release first means there is no newer beta."""
        spec = target.spec
        beta_rx = _compile(spec["asset"])
        stable_rx = _compile(spec["_stable_asset"]) if spec.get("_stable_asset") else None
        same_names = spec["asset"] == spec.get("_stable_asset")
        for rel in self._gh_get(f"https://api.github.com/repos/{spec['repo']}/releases?per_page=30"):
            if rel.get("draft"):
                continue
            pre = bool(rel.get("prerelease"))
            names = rel.get("assets", [])
            hit = next((a for a in names if beta_rx.search(a["name"])), None)
            if hit and (pre or not same_names):
                digest = hit.get("digest") or ""
                tag = rel.get("tag_name", "")
                return Resolved(hit["browser_download_url"], hit["name"], re.sub(r"^[^\d]*", "", tag) or tag,
                                f"{tag}|{hit.get('id')}|{hit.get('updated_at')}", int(hit.get("size") or 0),
                                digest.split(":", 1)[1] if digest.startswith("sha256:") else "")
            if not pre and stable_rx and any(stable_rx.search(a["name"]) for a in names):
                return None
        return None

    # -- direct "latest" links ---------------------------------------------- #
    def _direct(self, target: Target) -> Resolved:
        url = target.spec["url"]
        try:
            resp = _open(url, method="HEAD")
        except urllib.error.HTTPError as e:
            if e.code not in (400, 403, 405, 501):
                raise
            resp = _open(url, headers={"Range": "bytes=0-0"})
        with resp:
            final = resp.geturl()
            headers = resp.headers
        size = 0
        cr = headers.get("Content-Range", "")
        if "/" in cr:
            try:
                size = int(cr.rsplit("/", 1)[1])
            except ValueError:
                pass
        elif headers.get("Content-Length"):
            size = int(headers["Content-Length"])
        filename = _filename_from_headers(headers, final)
        version = guess_version(filename) or guess_version(final)
        if target.spec.get("version"):          # explicit regex, tried on the name, then the URL
            m = re.search(target.spec["version"], filename) or re.search(target.spec["version"], final)
            version = m.group(0) if m else ""
        if not version and target.spec.get("version_url"):      # the vendor's own list of versions
            try:
                with _open(target.spec["version_url"]) as r:
                    m = re.search(target.spec.get("version_find") or r'"(?:productVersion|version)":\s*"(\d+(?:\.\d+)+[\w.\-]*)"',
                                  r.read(1 << 20).decode("utf-8", "replace"))
                version = m.group(1) if m else ""
            except OSError:
                pass                    # only used for the file name, so not worth failing for
        sha = ""
        if target.spec.get("sha256_url"):
            with _open(target.spec["sha256_url"]) as r:
                m = re.search(r"\b([0-9a-fA-F]{64})\b\s+\*?([^\r\n]+)", r.read(4096).decode("ascii", "replace"))
            if not m or m.group(2).strip() != filename:
                raise UpdateError("The published checksum does not match this file name yet; try again later")
            sha = m.group(1).lower()
        fp = "|".join(x for x in (final, headers.get("ETag", ""), headers.get("Last-Modified", ""),
                                  str(size)) if x)
        return Resolved(final, filename, version, fp, size, sha)

    # -- plain HTML directory listings (e.g. VideoLAN) ---------------------- #
    def _html_index(self, target: Target) -> Resolved:
        spec = target.spec
        asset_rx = _compile(spec["asset"])

        def hrefs(page):
            with _open(page) as r:
                return re.findall(spec.get("href") or r'href="([^"]+)"', r.read().decode("utf-8", "replace"), re.I)

        def version_of(name):
            m = re.search(spec["version"], name) if spec.get("version") else None
            return m.group(0) if m else guess_version(name)

        def vkey(item):
            return [int(x) for x in re.findall(r"\d+", version_of(item[0]) or "0")]

        pages = [spec["index"]]
        if spec.get("dir"):          # one folder per release: newest first, until one has the file
            dirs = {h for h in hrefs(spec["index"]) if re.search(spec["dir"], h)}
            dirs = sorted(dirs, key=lambda h: [int(x) for x in re.findall(r"\d+", h)], reverse=True)
            pages = [urllib.parse.urljoin(spec["index"], d + spec.get("path", "")) for d in dirs[:4]]
        names, index = set(), spec["index"]
        for index in pages:
            try:
                found = hrefs(index)
            except urllib.error.HTTPError as ex:
                if ex.code != 404 or not spec.get("dir"):
                    raise
                continue             # a release that is still being prepared
            for href in found:
                name = os.path.basename(urllib.parse.unquote(href.split("?")[0]))
                if asset_rx.search(name):
                    names.add((name, href))
            if names:
                break
        if not names:
            raise UpdateError(f"Nothing matching /{spec['asset']}/ at {spec['index']}")
        name, href = max(names, key=vkey)
        url = spec["base"] + name if spec.get("base") else urllib.parse.urljoin(index, href)
        sha, size = "", 0
        if spec.get("sha256_file"):
            with _open(urllib.parse.urljoin(index, spec["sha256_file"])) as r:
                sums = r.read().decode("utf-8", "replace")
            m = re.search(r"^([0-9a-fA-F]{64})\s+\*?(?:[\w.\-]+/)*" + re.escape(name) + r"\s*$", sums, re.M)
            if not m:
                raise UpdateError("The published checksum list does not have this file yet; try again later")
            sha = m.group(1).lower()
        if spec.get("dir") or spec.get("sha256_file"):      # big images: know the size before starting
            with _open(url, method="HEAD") as r:
                size = int(r.headers.get("Content-Length") or 0)
        if spec.get("sha256_suffix"):
            try:
                with _open(url + spec["sha256_suffix"]) as r:
                    m = re.search(r"\b[0-9a-fA-F]{64}\b", r.read().decode("ascii", "replace"))
                    sha = m.group(0).lower() if m else ""
            except urllib.error.URLError:
                pass
        return Resolved(url, name, version_of(name), f"{url}|{sha}", size, sha)

    # -- Fedora's own list of releases -------------------------------------- #
    def _fedora(self, target: Target) -> Resolved:
        spec = target.spec
        best = None
        for item in _read_json("https://fedoraproject.org/releases.json"):
            name = os.path.basename(item.get("link", ""))
            if (item.get("arch") == spec["arch"] and str(item.get("version", "")).isdigit()    # not "45 Beta"
                    and target.pattern.search(name) and (best is None or int(item["version"]) > int(best["version"]))):
                best = item
        if not best or not re.fullmatch(r"[0-9a-fA-F]{64}", best.get("sha256") or ""):
            raise UpdateError("Fedora's release list has no matching image with a checksum")
        name = os.path.basename(best["link"])
        return Resolved(best["link"], name, re.search(spec["version"], name).group(0), best["sha256"],
                        int(best.get("size") or 0), best["sha256"].lower())


# --------------------------------------------------------------------------- #
# Downloader with pause / resume / cancel
# --------------------------------------------------------------------------- #
class Controls:
    """Shared flags the GUI flips to pause or cancel the worker thread."""

    def __init__(self):
        self.running = threading.Event()
        self.running.set()
        self.cancelled = threading.Event()

    def pause(self):
        self.running.clear()

    def resume(self):
        self.running.set()

    def cancel(self):
        self.cancelled.set()
        self.running.set()

    @property
    def paused(self) -> bool:
        return not self.running.is_set()


ProgressFn = Callable[[int, int, float], None]


def download(res: Resolved, dest: str, controls: Controls, progress: ProgressFn, keep_as: str = "") -> None:
    """Download to dest via dest.part, resuming a matching partial file if present.
    keep_as: once the new file is verified, rename an existing dest to this instead of overwriting it."""
    part = dest + ".part"
    meta = part + ".json"
    done = 0
    begun = file_info(part)
    if begun:
        try:
            with open(meta, encoding="utf-8") as f:
                if json.load(f).get("fingerprint") == res.fingerprint:
                    done = begun.size
        except (OSError, ValueError):
            pass
    if done == 0 and begun:
        os.remove(part)
    with open(meta, "w", encoding="utf-8") as f:
        json.dump({"fingerprint": res.fingerprint, "url": res.url}, f)

    total = res.size
    free = shutil.disk_usage(os.path.dirname(dest)).free
    if total and total - done > free:
        raise UpdateError(f"Not enough disk space: needs {(total - done) / 1e9:.1f} GB, {free / 1e9:.1f} GB free "
                          f"(the old version is only deleted after the new one is verified)")
    started, base = time.monotonic(), done
    while True:
        if controls.cancelled.is_set():
            raise Cancelled()
        headers = {"Range": f"bytes={done}-"} if done else {}
        try:
            resp = _open(res.url, headers=headers, timeout=60)
        except urllib.error.HTTPError as e:
            if e.code == 416 and total and done >= total:
                break
            raise
        with resp:
            final = resp.geturl()
            if not final.lower().startswith("https://") and not res.sha256:
                raise UpdateError(f"Refusing non-HTTPS download without a checksum: {final}")
            if done and resp.status != 206:      # server ignored Range: start over
                done, base, started = 0, 0, time.monotonic()
            mode = "ab" if done else "wb"
            if not total:
                length = resp.headers.get("Content-Length")
                total = (int(length) + done) if length else 0
            paused = False
            with open(part, mode) as out:
                while True:
                    if controls.cancelled.is_set():
                        raise Cancelled()
                    if controls.paused:
                        paused = True
                        break
                    chunk = resp.read(CHUNK)
                    if not chunk:
                        break
                    out.write(chunk)
                    done += len(chunk)
                    elapsed = max(time.monotonic() - started, 1e-6)
                    progress(done, total, (done - base) / elapsed)
        if paused:
            progress(done, total, 0.0)
            controls.running.wait()               # sleep until Resume or Cancel
            started, base = time.monotonic(), done
            continue
        break

    if total and done != total:
        raise UpdateError(f"Download incomplete ({done} of {total} bytes); run Update again to resume")
    if res.sha256:
        h = hashlib.sha256()
        with open(part, "rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                h.update(block)
        if h.hexdigest().lower() != res.sha256.lower():
            os.remove(part)
            raise UpdateError("SHA-256 checksum mismatch: file deleted (corrupt or tampered)")
    if keep_as and file_info(dest):
        os.replace(dest, keep_as)
    os.replace(part, dest)
    try:
        os.remove(meta)
    except OSError:
        pass


# --------------------------------------------------------------------------- #
# Finding older versions
# --------------------------------------------------------------------------- #
DATE_RX = re.compile(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)")
PRERELEASE_RX = re.compile(r"(?<![a-z])(alpha|beta|rc|pre|preview|dev|insiders?|nightly)(?![a-z])|\d(a|b|rc)\d", re.I)


@dataclass
class OlderFile:
    file: LocalFile
    version: str            # "" when the file name doesn't say
    newer: LocalFile        # the file that replaces it
    certain: bool           # False: judged by the file date, because a version is missing


def file_version(name: str) -> str:
    aside = OLDER_RX.search(name)
    if aside:
        return aside.group(1)
    date = DATE_RX.search(name)
    return date.group(0) if date else guess_version(name)


def version_with(target: Target):
    """How to read the version from this target's file names; some entries say where it is."""
    rx = target.spec.get("version")

    def version(name):
        m = re.search(rx, name) if rx and not OLDER_RX.search(name) else None
        return m.group(0) if m else file_version(name)
    return version


def _is_newer(a: str, b: str, version=None) -> Optional[bool]:
    """Is file name a a newer version than file name b? None when the names don't tell."""
    version = version or file_version

    def digits(text):
        return [int(x) for x in re.findall(r"\d+", text)]

    def key(version):
        main = re.match(r"[\d._-]*\d", version).group(0)
        nums = digits(main)
        while nums and nums[-1] == 0:
            nums.pop()
        rest = version[len(main):]
        return nums, not rest, digits(rest)          # 2.0-rc1 < 2.0

    if re.sub(r"\d+", "#", a.lower()) == re.sub(r"\d+", "#", b.lower()):
        return digits(a) > digits(b)                 # same name apart from the numbers
    va, vb = version(a), version(b)
    if not (va[:1].isdigit() and vb[:1].isdigit()):
        return None
    return key(va) > key(vb)


def find_older(folder: str, entries: list, subs=()) -> list:
    """Older versions in the main folder and the chosen subfolders, each folder on its own."""
    out = _find_older(folder, entries)
    for name in subs:
        found = _find_older(os.path.join(folder, name), entries)
        for o in found:
            o.file.sub = o.newer.sub = name
        out += found
    return sorted(out, key=lambda o: (o.file.entry.name.lower(), o.file.rel.lower()))


def _find_older(folder: str, entries: list) -> list:
    """Files in the folder that have a newer version of the same program, for the same system, next to
    them. Never lists paid software, unknown files, subfolders, or the copy the app keeps up to date."""
    state = load_state(folder)
    current = {rec.get("filename") for rec in state.values()}
    betas = {rec.get("filename") for k, rec in state.items() if k.endswith(":beta")}
    files = [lf for lf in scan(folder, entries)
             if lf.entry and not lf.entry.paid and lf.target.platforms]

    def is_beta(lf):
        return lf.target.channel == "beta" or lf.name in betas or bool(PRERELEASE_RX.search(lf.name))

    out = []
    for lf in files:
        if lf.name in current:
            continue
        best, version = None, version_with(lf.target)
        for other in files:
            if (other is lf or other.set_aside or other.entry is not lf.entry
                    or other.target.platforms != lf.target.platforms
                    or (is_beta(other) and not is_beta(lf))):       # a beta never replaces a stable version
                continue
            if lf.set_aside and lf.plain == other.plain:
                newer, certain = True, True
            else:
                newer, certain = _is_newer(other.plain, lf.name if lf.set_aside else lf.plain, version), True
                if newer is None:       # no version in a name: older only if the app's own copy came later
                    newer = other.name in current and is_beta(other) == is_beta(lf) and lf.mtime < other.mtime
                    certain = False
            if newer and (best is None or (certain and not best.certain)
                          or (certain == best.certain and (other.name in current, bool(_is_newer(other.plain, best.newer.plain, version)))
                              > (best.newer.name in current, False))):
                best = OlderFile(lf, version(lf.name if lf.set_aside else lf.plain), other, certain)
        if best:
            out.append(best)
    return out


def delete_older(folder: str, entries: list, chosen: list, subs=()) -> tuple[list, list]:
    """Delete the chosen OlderFile items. Looks again first, so that a file which changed or is no
    longer an older version is left alone. Returns (deleted names, [(name, reason)] not deleted)."""
    still = {o.file.rel: o.file for o in find_older(folder, entries, subs)}
    deleted, failed = [], []
    for o in chosen:
        now = still.get(o.file.rel)
        if now is None or (now.size, now.mtime) != (o.file.size, o.file.mtime):
            failed.append((o.file.rel, "the file changed since it was listed"))
            continue
        try:
            os.remove(now.path)
            deleted.append(now.rel)
        except OSError as ex:
            failed.append((o.file.rel, ex.strerror or str(ex)))
    return deleted, failed


# --------------------------------------------------------------------------- #
# The update run
# --------------------------------------------------------------------------- #
@dataclass
class Summary:
    downloaded: list = field(default_factory=list)
    up_to_date: list = field(default_factory=list)
    deleted: list = field(default_factory=list)
    failed: list = field(default_factory=list)
    web_only: list = field(default_factory=list)    # (entry, files)
    available: list = field(default_factory=list)   # check-only: newer versions found
    paid: list = field(default_factory=list)        # (entry, files) commercial, never updated
    no_beta: list = field(default_factory=list)     # beta wanted, but stable is newest
    skipped_folders: list = field(default_factory=list)
    other_system: list = field(default_factory=list)   # nothing for the ticked systems
    cancelled: bool = False


class Updater:
    """Runs one update pass. `emit(kind, *args)` reports to the GUI (thread-safe queue)."""

    def __init__(self, cfg: dict, entries: list, emit: Callable, controls: Controls):
        self.cfg, self.entries, self.emit, self.controls = cfg, entries, emit, controls
        self.folder = cfg["folder"]
        self.resolver = Resolver(cfg.get("github_token", ""))
        self._build_status: dict = {}

    def selected_entries(self, files: list) -> list:
        present = {lf.entry.id for lf in files if lf.entry}
        tracked, untracked = set(self.cfg.get("tracked", [])), set(self.cfg.get("untracked", []))
        return [e for e in self.entries if (e.id in tracked or e.id in present) and e.id not in untracked]

    def run(self, check_only: bool = False) -> Summary:
        s = Summary()
        if not folder_exists(self.folder):
            os.makedirs(self.folder, exist_ok=True)
        subs = chosen_subfolders(self.cfg, self.entries)
        files = scan_all(self.folder, self.entries, subs)
        states = {name: load_state(os.path.join(self.folder, name)) for name in ("", *subs)}
        selected = self.selected_entries(files)
        platforms = set(self.cfg.get("platforms") or [current_platform()])
        wanted = os_folder(self.cfg)
        if wanted and not folder_exists(wanted) and platforms & set(OS_PLATFORMS):
            platforms -= set(OS_PLATFORMS)         # e.g. a drive that isn't connected: don't put images elsewhere
            s.failed.append(("Operating systems folder", f"{wanted} was not found, so its images were skipped"))
            self.emit("log", f"  ERROR: {wanted} was not found, so operating system images were skipped")
        beta_ids = set(self.cfg.get("beta", []))

        s.skipped_folders = [sf.name for sf in list_subfolders(self.folder, self.entries, with_size=False)
                             if sf.name not in subs]
        if subs:
            self.emit("log", "Subfolders looked after: " + ", ".join(subs))
        if s.skipped_folders:
            self.emit("log", "Subfolders left untouched: " + ", ".join(s.skipped_folders))

        jobs = []
        for e in selected:
            if e.paid:
                s.paid.append((e, [lf.rel for lf in files if lf.entry is e]))
                self.emit("status", e.id, "Paid - never updated")
                continue
            if not e.offline:
                s.web_only.append((e, [lf.rel for lf in files if lf.entry is e]))
                self.emit("status", e.id, "Web installer only")
                continue
            if not e.targets:
                self.emit("status", e.id, "Update by hand")
                continue
            # The ticked systems are a strict filter: files for other systems are left as they are.
            ts = [t for t in e.targets if platforms & set(t.platforms)]
            if not ts:
                s.other_system.append(e)
                self.emit("status", e.id, OTHER_SYSTEM)
            homes = {}
            for t in ts:
                homes[t.key] = self._homes(e, t, files, states, subs)
                jobs += [(e, t, sub) for sub in homes[t.key]]
            if e.id in beta_ids and e.has_beta:
                for t in e.beta_targets:        # a beta goes next to its stable version
                    if platforms & set(t.platforms):
                        jobs += [(e, t, sub) for sub in homes[t.key[:-len(":beta")]]]

        for sub, state in states.items():
            self._remove_unwanted_betas(sub, state, beta_ids, s)

        self.emit("log", f"Checking {len(jobs)} download(s) for {len(selected)} program(s)...")
        for i, (e, t, sub) in enumerate(jobs, 1):
            if self.controls.cancelled.is_set():
                s.cancelled = True
                break
            self.emit("overall", i - 1, len(jobs))
            label = (f"{e.name}{' BETA' if t.channel == 'beta' else ''} "
                     f"[{', '.join(PLATFORMS.get(p, p) for p in t.platforms)}]" + (f" in {sub}" if sub else ""))
            try:
                self._one(e, t, sub, label, files, states[sub], s, check_only)
            except Cancelled:
                s.cancelled = True
                self.emit("log", "Cancelled. Partial download kept; Update resumes it.")
                break
            except (UpdateError, urllib.error.URLError, OSError, ValueError, KeyError) as ex:
                msg = getattr(ex, "reason", None) or str(ex)
                s.failed.append((label, str(msg)))
                self._status(e, t, sub, "Error")
                self.emit("log", f"  ERROR {label}: {msg}")
            save_state(os.path.join(self.folder, sub), states[sub])
        self.emit("overall", len(jobs), len(jobs))
        return s

    def _homes(self, e: Entry, t: Target, files: list, states: dict, subs: dict) -> list:
        """The folder(s) one build belongs in: wherever it already is; if it is new, the subfolder
        chosen for its system; otherwise the main folder ("")."""
        def recorded(sub):
            name = states[sub].get(f"{e.id}:{t.key}", {}).get("filename")
            return bool(name) and file_info(os.path.join(self.folder, sub, name)) is not None
        have = [sub for sub in states if recorded(sub)
                or any(lf.sub == sub and lf.entry is e and lf.target is t for lf in files)]
        if have:
            return have
        for p in t.platforms:
            for sub, systems in subs.items():
                if p in systems:
                    return [sub]
        return [""]

    def _remove_unwanted_betas(self, sub: str, state: dict, beta_ids: set, s: Summary) -> None:
        """Beta switched off for a program -> remove the beta copy this app downloaded."""
        for key in [k for k in state if k.endswith(":beta")]:
            if key.split(":", 1)[0] in beta_ids:
                continue
            rec = state.pop(key)
            path = os.path.join(self.folder, sub, rec.get("filename", ""))
            if self.cfg.get("delete_old", True) and rec.get("filename") and file_info(path):
                os.remove(path)
                s.deleted.append(rec["filename"])
                self.emit("log", f"Beta switched off: deleted {rec['filename']}")
        if state or not sub:
            save_state(os.path.join(self.folder, sub), state)

    def _status(self, e: Entry, t: Target, sub: str, text: str) -> None:
        """One status per program; several builds are combined so none hides another."""
        per = self._build_status.setdefault(e.id, {})
        per[f"{t.key}:{sub}"] = text
        texts = list(dict.fromkeys(per.values()))
        if len(texts) > 1:
            texts = [f"{'/'.join(PLATFORMS.get(p, p) for p in k.split(':')[0].split(','))}: {v}" for k, v in per.items()]
        self.emit("status", e.id, " | ".join(texts))

    def _names(self, state: dict, eid: str, beta: bool) -> set:
        return {rec.get("filename") for k, rec in state.items()
                if k.startswith(eid + ":") and k.endswith(":beta") == beta}

    def _one(self, e: Entry, t: Target, sub: str, label: str, files: list, state: dict, s: Summary,
             check_only: bool) -> None:
        beta = t.channel == "beta"
        folder = os.path.join(self.folder, sub) if sub else self.folder
        files = [lf for lf in files if lf.sub == sub]          # other folders are never affected
        status = (lambda text: self.emit("beta_status", e.id, text)) if beta else \
                 (lambda text: self._status(e, t, sub, text))
        self.emit("log", f"{label}: looking up latest version...")
        key = f"{e.id}:{t.key}"
        rec = state.get(key, {})
        res = self.resolver.resolve(t)
        if res is None:                       # beta wanted, but stable is the newest build
            s.no_beta.append(label)
            status("No beta newer than stable")
            self.emit("log", "  no beta newer than the stable version right now")
            if rec and self.cfg.get("delete_old", True):
                path = os.path.join(folder, rec.get("filename", ""))
                if rec.get("filename") and rec["filename"] not in self._names(state, e.id, False) \
                        and file_info(path):
                    os.remove(path)
                    s.deleted.append(rec["filename"])
                    self.emit("log", f"  deleted outdated beta: {rec['filename']}")
            state.pop(key, None)
            return
        original, res.filename = res.filename, e.saved_name(res.filename, res.version)
        if beta:   # only ever delete earlier betas, never a stable copy
            keep = self._names(state, e.id, False)
            old = [lf for lf in files if lf.entry is e and lf.name not in keep
                   and (lf.target is t or lf.name == rec.get("filename"))]
        else:      # never delete a beta copy while updating stable
            keep = self._names(state, e.id, True)
            old = [lf for lf in files if lf.entry is e and lf.target is t and lf.name not in keep]

        def is_current(name):
            there = file_info(os.path.join(folder, name))
            return there is not None and (
                (rec.get("fingerprint") == res.fingerprint and rec.get("filename", name) == name)
                # versioned filename already on disk -> same version
                or bool(res.version and res.version in name
                        and (not res.size or there.size == res.size))
                # fixed filename (e.g. Chrome MSI) seen for the first time -> compare size
                or bool(not rec and res.size and there.size == res.size)
            )

        current = is_current(res.filename)
        if not current:         # already here under its original name (or the version is unknown today): leave it
            names = [e.saved_name(original), original] + ([rec["filename"]] if rec.get("filename") and not res.version else [])
            here = next((n for n in names if n != res.filename and is_current(n)), None)
            if here:
                res.filename, current = here, True
        dest = os.path.join(folder, res.filename)
        if current:
            s.up_to_date.append(label)
            status(f"Up to date {res.version}".strip())
            self.emit("log", f"  up to date: {res.filename}")
            state[key] = {**rec, "filename": res.filename, "version": res.version, "channel": t.channel,
                          "fingerprint": res.fingerprint, "url": res.url}
        elif check_only:
            s.available.append((label, res.version or res.filename))
            status(f"Update to {res.version}" if res.version else "Update available")
            self.emit("log", f"  update available: {res.filename}")
            return
        else:
            status(f"Downloading {res.version}".strip())
            self.emit("log", f"  downloading {res.filename} from {urllib.parse.urlparse(res.url).netloc}")
            self.emit("file", res.filename)
            for end in (".part", ".part.json"):      # carry on with a download begun under the original name
                begun = os.path.join(folder, original) + end
                if file_info(begun) and not file_info(dest + end):
                    os.replace(begun, dest + end)
            progress = lambda d, tot, spd: self.emit("progress", d, tot, spd)  # noqa: E731
            before = file_info(dest)
            if not self.cfg.get("delete_old", True) and before:
                made = time.strftime("%Y-%m-%d", time.localtime(before.mtime))
                aside = older_name(folder, res.filename, rec.get("version") or made)
                download(res, dest, self.controls, progress, os.path.join(folder, aside))
                self.emit("log", f"  kept the previous copy as {aside}")
            else:
                download(res, dest, self.controls, progress)
            s.downloaded.append((label, res.filename))
            self.emit("log", "  done" + (" (SHA-256 verified)" if res.sha256 else ""))
            status(f"Updated to {res.version}".strip())
            state[key] = {"filename": res.filename, "version": res.version, "channel": t.channel,
                          "fingerprint": res.fingerprint, "url": res.url,
                          "sha256": res.sha256, "downloaded": time.strftime("%Y-%m-%d %H:%M")}

        if self.cfg.get("delete_old", True):
            line = t.spec.get("line")       # operating systems: replace 26.04 by 26.04.1, but keep 24.04
            if line:
                def release(name):
                    m = re.search(line, name, re.I)
                    return m.group(0).lower() if m else None
                old = [lf for lf in old if release(lf.plain) == release(original)]
            for lf in old:
                if _is_newer(lf.plain, original, version_with(t)):      # e.g. a test version: never go back
                    self.emit("log", f"  kept {lf.name}: it is newer than {res.filename}")
                    continue
                if lf.name != res.filename and file_info(lf.path):
                    os.remove(lf.path)
                    s.deleted.append(lf.name)
                    self.emit("log", f"  deleted old version: {lf.name}")
