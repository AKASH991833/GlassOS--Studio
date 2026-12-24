"""Build-aware background-glass provider bridge. Downloads only pinned official releases.

This is not a new shell injection engine. ExplorerBlurMica is prepared for
explicit publisher-directed installation. TranslucentTB is an opt-in portable
helper, supervised only for this app's own session.
"""
from __future__ import annotations
import configparser
import hashlib
import io
import json
import os
import re
import shutil
import stat
import struct
import tempfile
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from .core import atomic_write, write_json, read_json

MAX_ARCHIVE = 150 * 1024 * 1024
MAX_UNPACKED = 450 * 1024 * 1024
MAX_FILES = 3000
ALLOWED_HOSTS = {"api.github.com", "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}

@dataclass(frozen=True)
class Provider:
    key: str
    name: str
    repository: str
    version: str
    asset: str
    binary: str
    release_url: str

EXPLORER = Provider("explorer", "ExplorerBlurMica", "Maplespe/ExplorerBlurMica", "2.1.0", "Release_x64.zip",
                    "ExplorerBlurMica.dll", "https://github.com/Maplespe/ExplorerBlurMica/releases/tag/2.1.0")
TASKBAR = Provider("taskbar", "TranslucentTB", "TranslucentTB/TranslucentTB", "2026.4", "TranslucentTB-portable-x64.zip",
                   "TranslucentTB.exe", "https://github.com/TranslucentTB/TranslucentTB/releases/tag/2026.4")

def compatibility(build: int, ubr: int | None, machine: str):
    if machine.lower() not in ("amd64", "x86_64"):
        return "blocked", "The selected provider releases are x64 only."
    if build < 22000:
        return "blocked", "Windows 11 required."
    if build not in (22000, 22621, 22631, 26100, 26200, 26300):
        return "blocked", f"Unreviewed Windows build {build}; external shell providers are blocked."
    full = str(build) if ubr is None else f"{build}.{ubr}"
    if build == 26300:
        return "experimental", f"Build {full}: newer shell; earlier 26300 revisions have reported Explorer/Taskbar styling issues. Test individually."
    return "experimental", f"Build {full}: provider behavior must be verified on this machine."

def explorer_config(material: str, tint: int, color: str = "#132543") -> bytes:
    modes = {"acrylic": 1, "clear-blur": 3, "mica": 2, "mica-alt": 4}
    if material not in modes or type(tint) is not int or not 0 <= tint <= 220:
        raise ValueError("Invalid Explorer material or tint.")
    if not isinstance(color, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
        raise ValueError("Invalid Explorer tint color.")
    rgb = [int(color[i:i+2], 16) for i in (1, 3, 5)]
    config = configparser.ConfigParser()
    config.optionxform = str
    config["config"] = {"effect": str(modes[material]), "clearAddress": "true", "clearBarBg": "true",
                        "clearWinUIBg": "true", "showLine": "true"}
    config["light"] = dict(r="230", g="238", b="250", a=str(tint))
    config["dark"] = dict(zip(("r", "g", "b", "a"), map(str, (*rgb, tint))))
    out = io.StringIO()
    config.write(out, space_around_delimiters=False)
    return out.getvalue().encode("utf-8")

def taskbar_config(material: str, tint: int, color: str, blur: int):
    if material not in ("clear", "blur", "acrylic", "normal") or type(tint) is not int or not 0 <= tint <= 220:
        raise ValueError("Invalid taskbar material or tint.")
    if not isinstance(color, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
        raise ValueError("Invalid taskbar tint color.")
    if type(blur) is not int or not 0 <= blur <= 50:
        raise ValueError("Blur radius must be 0–50.")
    appearance = {"accent": material, "color": "#00000000" if material == "clear" else f"{color}{tint:02X}",
                  "show_peek": True, "show_line": False, "blur_radius": blur}
    # Desktop appearance is also the fallback for other disabled modes.
    return {"desktop_appearance": appearance,
            **{f"{mode}_appearance": {"enabled": False, **appearance} for mode in
               ("visible_window", "maximized_window", "start_opened", "search_opened", "task_view_opened")},
            "battery_saver_appearance": {"enabled": True, "accent": "normal", "color": "#00000000",
                                         "show_peek": True, "show_line": True, "blur_radius": 0},
            "ignored_windows": {"window_class": [], "window_title": [], "process_name": []},
            "hide_tray": False, "disable_saving": False, "verbosity": "warn"}

def sha256_file(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda:f.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()

def _allowed_url(url):
    p = urllib.parse.urlsplit(url)
    return p.scheme == "https" and p.hostname in ALLOWED_HOSTS and not p.username and not p.password and p.port in (None, 443)

class OfficialRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _allowed_url(newurl):
            raise ValueError("Publisher download redirected to an unapproved host.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def _open(url):
    if not _allowed_url(url):
        raise ValueError("Non-publisher download URL refused.")
    request = urllib.request.Request(url, headers={"User-Agent": "GlassOS-Studio/2.0", "Accept": "application/vnd.github+json" if "api.github.com" in url else "application/octet-stream"})
    return urllib.request.build_opener(OfficialRedirect()).open(request, timeout=30)

def select_asset(provider, release):
    if release.get("tag_name") != provider.version or release.get("draft") or release.get("prerelease"):
        raise ValueError("Publisher release metadata did not match the pinned stable version.")
    matches = [a for a in release.get("assets", []) if a.get("name") == provider.asset]
    if len(matches) != 1:
        raise ValueError("Expected x64 release archive was not found.")
    asset = matches[0]
    expected = f"https://github.com/{provider.repository}/releases/download/{provider.version}/{provider.asset}"
    if asset.get("browser_download_url") != expected:
        raise ValueError("Publisher asset URL mismatch.")
    digest = asset.get("digest") or ""
    if not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest):
        raise ValueError("Publisher metadata has no SHA-256 digest. Automatic installation is blocked; review the official release manually.")
    if type(asset.get("size")) is not int or not 0 < asset["size"] <= MAX_ARCHIVE:
        raise ValueError("Publisher archive size is outside the safety limit.")
    return expected, digest.split(":")[1].lower(), asset["size"]

def _safe_member(name):
    if not name or "\\" in name or ":" in name or name.startswith("/") or "\x00" in name:
        raise ValueError("Unsafe archive path.")
    pieces = PurePosixPath(name).parts
    if not pieces or any(p in (".", "..") or p.endswith((" ", ".")) or
                         re.fullmatch(r"(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", p)
                         for p in pieces):
        raise ValueError("Unsafe archive path.")
    return Path(*pieces)

def extract_archive(archive, dest):
    dest = Path(dest)
    with zipfile.ZipFile(archive) as z:
        infos = z.infolist()
        if len(infos) > MAX_FILES or sum(x.file_size for x in infos) > MAX_UNPACKED:
            raise ValueError("Archive exceeds safe extraction limits.")
        seen = set()
        for info in infos:
            # Some Windows publishers use backslashes. Validate after normalization.
            name = info.orig_filename.replace(chr(92), "/")
            p = _safe_member(name)
            key = str(p).casefold()
            if key in seen:
                raise ValueError("Duplicate archive entry.")
            seen.add(key)
            if stat.S_ISLNK(info.external_attr >> 16) or info.flag_bits & 1:
                raise ValueError("Links or encrypted archive entries are not supported.")
            out = dest / p
            if name.endswith("/"):
                out.mkdir(parents=True, exist_ok=True)
            else:
                out.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, out.open("xb") as f:
                    shutil.copyfileobj(src, f)

def _assert_x64(path):
    with Path(path).open("rb") as f:
        head = f.read(64)
        if len(head) != 64 or head[:2] != b"MZ":
            raise ValueError("Expected a Windows binary.")
        pos = struct.unpack_from("<I", head, 60)[0]
        if pos > 1024*1024:
            raise ValueError("Invalid PE header.")
        f.seek(pos)
        pe = f.read(6)
    if pe != b"PE\0\0\x64\x86":
        raise ValueError("Expected x64 PE binary.")

def prepare_provider(provider, storage, opener=_open):
    """Fetch from official publisher, check exact SHA-256 and size, safe extract.
    Does not execute or register anything.
    """
    root = Path(storage) / f"{provider.key}-{provider.version}"
    if root.exists():
        return verify_provider(provider, root)
    root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="glassos-provider-", dir=root.parent) as staging:
        metadata_url = f"https://api.github.com/repos/{provider.repository}/releases/tags/{provider.version}"
        with opener(metadata_url) as resp:
            raw = resp.read(2*1024*1024+1)
        if len(raw)>2*1024*1024:
            raise ValueError("Release metadata too large.")
        url, digest, size = select_asset(provider, json.loads(raw))
        archive = Path(staging)/"asset.zip"
        with opener(url) as resp, archive.open("wb") as out:
            total=0
            for block in iter(lambda:resp.read(1024*1024), b""):
                total += len(block)
                if total > size or total > MAX_ARCHIVE:
                    raise ValueError("Download exceeds publisher size.")
                out.write(block)
        if total != size or sha256_file(archive) != digest:
            raise ValueError("Publisher archive failed SHA-256 or size verification.")
        extracted=Path(staging)/"package"
        extracted.mkdir()
        extract_archive(archive, extracted)
        bins = [p for p in extracted.rglob("*") if p.is_file() and p.name.casefold()==provider.binary.casefold()]
        if len(bins)!=1:
            raise ValueError("Expected exactly one provider binary.")
        binary=bins[0]
        _assert_x64(binary)
        hashes={p.relative_to(extracted).as_posix():sha256_file(p) for p in extracted.rglob("*")
                if p.is_file() and p.name.casefold() not in ("config.ini","settings.json")}
        # A manifest covers every executable / DLL and all other immutable files.
        write_json(extracted/"glassos-provider.json", {"provider":provider.key, "version":provider.version,
                   "archive_sha256":digest, "binary":binary.relative_to(extracted).as_posix(), "files":hashes})
        extracted.rename(root)
    return verify_provider(provider,root)

def verify_provider(provider, root):
    root=Path(root)
    manifest=read_json(root/"glassos-provider.json")
    if manifest.get("provider")!=provider.key or manifest.get("version")!=provider.version:
        raise ValueError("Provider manifest does not match the selected release.")
    files=manifest.get("files")
    if not isinstance(files,dict) or not files:
        raise ValueError("Missing provider file manifest.")
    bin_rel=manifest.get("binary")
    if bin_rel not in files:
        raise ValueError("Missing provider executable in manifest.")
    tracked=set(files)
    for rel,digest in files.items():
        p=root/_safe_member(rel)
        if p.is_symlink() or not p.is_file() or sha256_file(p)!=digest:
            raise ValueError(f"Provider integrity failure: {rel}")
    for p in root.rglob("*"):
        if p.is_symlink():
            raise ValueError("Provider contains a link.")
        if p.is_file() and p.name.lower().endswith((".dll",".exe",".com",".ocx",".pyd")) and p.relative_to(root).as_posix() not in tracked:
            raise ValueError("Untracked executable in provider package.")
    binary=root/_safe_member(bin_rel)
    if binary.name.casefold()!=provider.binary.casefold():
        raise ValueError("Incorrect provider binary.")
    _assert_x64(binary)
    return binary

def prepare_explorer_configuration(binary, material, tint, color):
    """Make a provider configuration, not a shell registration."""
    binary=Path(binary)
    if binary.name.casefold()!="explorerblurmica.dll":
        raise ValueError("Not the expected Explorer provider.")
    path=binary.parent/"config.ini"
    original=path.with_name("config.ini.glassos-original")
    if path.exists() and not original.exists():
        atomic_write(original,path.read_bytes())
    atomic_write(path,explorer_config(material,tint,color))
    return path

def restore_explorer_configuration(binary):
    binary=Path(binary)
    if binary.name.casefold()!="explorerblurmica.dll":
        raise ValueError("Not the expected Explorer provider.")
    path=binary.parent/"config.ini"
    original=path.with_name("config.ini.glassos-original")
    if not original.exists():
        return False
    atomic_write(path,original.read_bytes())
    original.unlink()
    return True
