"""Theme validation, durable transactions and recovery. No Windows dependencies."""
from __future__ import annotations
import base64
import dataclasses
import json
import os
import re
import tempfile
from pathlib import Path

VERSION = 1
MAX_JSON = 256 * 1024
PERSONALIZE = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
DWM = r"Software\Microsoft\Windows\DWM"
REGISTRY_KEYS = {
    "apps_light": (PERSONALIZE, "AppsUseLightTheme"),
    "system_light": (PERSONALIZE, "SystemUsesLightTheme"),
    "transparency": (PERSONALIZE, "EnableTransparency"),
    "titlebar_color": (DWM, "ColorPrevalence"),
    "accent": (DWM, "AccentColor"),
}
TERMINAL_ID = "{673101bd-4390-43d7-a9fc-924371eef9dc}"


@dataclasses.dataclass(frozen=True)
class Theme:
    name: str = "Midnight Glass"
    dark_apps: bool = True
    dark_system: bool = True
    transparency: bool = True
    color_titlebar: bool = False
    accent: str = "#76A9FF"
    terminal_profile: bool = True
    terminal_acrylic: bool = True
    terminal_opacity: int = 76
    explorer_opacity: int = 89

    @classmethod
    def parse(cls, data):
        if type(data) is not dict or set(data) - {f.name for f in dataclasses.fields(cls)}:
            raise ValueError("Theme contains unknown settings.")
        theme = cls(**data)
        if type(theme.name) is not str or not theme.name.strip() or len(theme.name) > 60:
            raise ValueError("Theme name must contain 1–60 characters.")
        if type(theme.accent) is not str or not re.fullmatch(r"#[0-9a-fA-F]{6}", theme.accent):
            raise ValueError("Accent must be a #RRGGBB color.")
        for key in ("dark_apps", "dark_system", "transparency", "color_titlebar", "terminal_profile", "terminal_acrylic"):
            if type(getattr(theme, key)) is not bool:
                raise ValueError(f"{key} must be true or false.")
        for key, minimum in (("terminal_opacity", 50), ("explorer_opacity", 70)):
            value = getattr(theme, key)
            if type(value) is not int or not minimum <= value <= 100:
                raise ValueError(f"{key} must be {minimum}–100.")
        return theme


PRESETS = (
    Theme(),
    Theme("Frost Glass", False, False, True, False, "#90B9E8", True, True, 85, 94),
    Theme("Cyber Glass", True, True, True, True, "#30E8AC", True, True, 72, 87),
    Theme("Liquid Glass", True, True, True, False, "#9C8AFF", True, True, 66, 85),
    Theme("Ember Glass", True, True, True, True, "#F17D63", True, True, 82, 93),
    Theme("Performance", True, True, False, False, "#83A5C9", True, False, 100, 100),
)


def atomic_write(path: Path, content: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="." + path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def write_json(path, data):
    atomic_write(Path(path), (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def read_json(path):
    path = Path(path)
    with path.open("rb") as f:
        raw = f.read(MAX_JSON + 1)
    if len(raw) > MAX_JSON:
        raise ValueError("JSON exceeds the 256 KB safety limit.")
    return json.loads(raw.decode("utf-8-sig"))


def export_theme(path, theme):
    write_json(path, {"version": VERSION, "theme": dataclasses.asdict(Theme.parse(dataclasses.asdict(theme)))})


def import_theme(path):
    doc = read_json(path)
    if type(doc) is not dict or set(doc) != {"version", "theme"} or type(doc["version"]) is not int or doc["version"] != VERSION:
        raise ValueError("Unsupported theme file version.")
    return Theme.parse(doc["theme"])


def accent_dword(hex_color):
    rgb = int(hex_color[1:], 16)
    # DWM stores a DWORD in AABBGGRR byte order.
    return 0xFF000000 | ((rgb & 255) << 16) | (rgb & 0xFF00) | ((rgb >> 16) & 255)


def terminal_fragment(theme):
    profile = {
        "guid": TERMINAL_ID,
        "name": "GlassOS • PowerShell",
        "commandline": "powershell.exe -NoLogo",
        "opacity": theme.terminal_opacity,
        "useAcrylic": theme.terminal_acrylic,
        "font": {"face": "Cascadia Mono", "size": 11},
        "colorScheme": "Campbell",
        "cursorShape": "bar",
    }
    return (json.dumps({"profiles": [profile]}, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def encode_bytes(value):
    return None if value is None else base64.b64encode(value).decode("ascii")


def decode_bytes(value):
    if value is None:
        return None
    if type(value) is not str or len(value) > 180000:
        raise ValueError("Invalid terminal recovery data.")
    return base64.b64decode(value, validate=True)


def validate_snapshot(s):
    if type(s) is not dict or set(s) != {"registry", "terminal"}:
        raise ValueError("Invalid recovery snapshot.")
    if type(s["registry"]) is not dict or set(s["registry"]) != set(REGISTRY_KEYS):
        raise ValueError("Recovery registry entries do not match the allowlist.")
    for value in s["registry"].values():
        if value is not None and (type(value) is not int or not 0 <= value <= 0xFFFFFFFF):
            raise ValueError("Invalid registry recovery DWORD.")
    decode_bytes(s["terminal"])
    return s


class RecoveryError(RuntimeError):
    pass


class Engine:
    """Backend must provide registry get/set, terminal read/write, refresh, guard.

    Always save the initial baseline before the first change. A second journal
    records the immediately preceding state, even across a process interruption.
    """
    def __init__(self, backend, data_dir):
        self.backend = backend
        self.root = Path(data_dir)
        self.baseline = self.root / "baseline.json"
        self.pending = self.root / "pending.json"
        self.last_theme = self.root / "last-theme.json"

    def _capture(self):
        return validate_snapshot({
            "registry": {k: self.backend.get(k) for k in REGISTRY_KEYS},
            "terminal": encode_bytes(self.backend.read_terminal()),
        })

    def _read_snapshot(self, path):
        doc = read_json(path)
        if type(doc) is not dict or set(doc) != {"version", "snapshot"} or type(doc["version"]) is not int or doc["version"] != VERSION:
            raise ValueError("Unsupported recovery file.")
        return validate_snapshot(doc["snapshot"])

    def _save_snapshot(self, path, snapshot):
        write_json(path, {"version": VERSION, "snapshot": validate_snapshot(snapshot)})

    def _restore_snapshot(self, snapshot):
        validate_snapshot(snapshot)
        errors = []
        for k, value in snapshot["registry"].items():
            try:
                self.backend.set(k, value)
            except Exception as e:
                errors.append(f"{k}: {e}")
        try:
            self.backend.write_terminal(decode_bytes(snapshot["terminal"]))
        except Exception as e:
            errors.append(f"Terminal: {e}")
        try:
            self.backend.refresh()
        except Exception as e:
            errors.append(f"Refresh: {e}")
        if errors:
            raise RecoveryError("Recovery incomplete; files retained. " + "; ".join(errors))

    def recover_interrupted(self):
        if not self.pending.exists():
            return False
        self._restore_snapshot(self._read_snapshot(self.pending))
        self.pending.unlink()
        return True

    def apply(self, theme):
        theme = Theme.parse(dataclasses.asdict(theme))
        self.backend.guard()
        if self.pending.exists():
            raise RecoveryError("Recover the interrupted transaction before applying another theme.")
        before = self._capture()
        if self.baseline.exists():
            self._read_snapshot(self.baseline)  # refuse to overwrite corrupt baseline
        else:
            self._save_snapshot(self.baseline, before)
        self._save_snapshot(self.pending, before)
        try:
            for key, value in {
                "apps_light": int(not theme.dark_apps),
                "system_light": int(not theme.dark_system),
                "transparency": int(theme.transparency),
                "titlebar_color": int(theme.color_titlebar),
            }.items():
                self.backend.set(key, value)
            if theme.color_titlebar:
                self.backend.set("accent", accent_dword(theme.accent))
            else:
                self.backend.set("accent", self._read_snapshot(self.baseline)["registry"]["accent"])
            self.backend.write_terminal(terminal_fragment(theme) if theme.terminal_profile else decode_bytes(self._read_snapshot(self.baseline)["terminal"]))
            self.backend.refresh()
        except Exception as exc:
            try:
                self.recover_interrupted()
            except Exception as rollback:
                raise RecoveryError(f"Apply failed: {exc}. {rollback}") from exc
            raise RecoveryError(f"Apply failed; previous settings restored: {exc}") from exc
        self.pending.unlink()
        try:
            export_theme(self.last_theme, theme)
        except OSError:
            return "Applied; unable to save the last selected theme."
        return "Applied. Some Windows surfaces may require reopening or signing out."

    def restore(self):
        # Restore baseline directly; retain it if there is any failure.
        if not self.baseline.exists():
            return self.recover_interrupted()
        baseline = self._read_snapshot(self.baseline)
        self._restore_snapshot(baseline)
        self.pending.unlink(missing_ok=True)
        self.baseline.unlink()
        self.last_theme.unlink(missing_ok=True)
        return True
