import dataclasses
import json
import tempfile
import unittest
from pathlib import Path
from glassos.core import (
    Engine, Theme, PRESETS, REGISTRY_KEYS, RecoveryError, TERMINAL_ID, accent_dword,
    terminal_fragment, export_theme, import_theme, read_json, write_json
)

class MemoryBackend:
    def __init__(self):
        self.registry = dict.fromkeys(REGISTRY_KEYS)
        self.registry.update(apps_light=1, system_light=1, transparency=0, titlebar_color=0, accent=0xFFAABBCC)
        self.terminal = b'original fragment\n'
        self.fail = None
        self.block = False
        self.refreshes = 0
    def guard(self):
        if self.block:
            raise RuntimeError("Unsupported configuration")
    def get(self, key):
        return self.registry[key]
    def set(self, key, value):
        if self.fail == key:
            self.fail = None
            raise OSError("simulated failure")
        self.registry[key] = value
    def read_terminal(self):
        return self.terminal
    def write_terminal(self, content):
        if self.fail == "terminal":
            self.fail = None
            raise OSError("simulated write failure")
        self.terminal = content
    def refresh(self):
        self.refreshes += 1

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)
        self.backend = MemoryBackend()
        self.engine = Engine(self.backend, self.path)
        self.original = self.backend.registry.copy()
        self.original_terminal = self.backend.terminal
    def tearDown(self):
        self.tmp.cleanup()
    def test_all_presets(self):
        for theme in PRESETS:
            self.assertEqual(Theme.parse(dataclasses.asdict(theme)), theme)
    def test_apply_and_restore(self):
        self.engine.apply(PRESETS[2])
        self.assertEqual(self.backend.registry["apps_light"], 0)
        self.assertEqual(self.backend.registry["transparency"], 1)
        self.assertEqual(self.backend.registry["accent"], accent_dword(PRESETS[2].accent))
        self.assertTrue(self.engine.baseline.exists())
        self.assertFalse(self.engine.pending.exists())
        self.assertTrue(self.engine.restore())
        self.assertEqual(self.backend.registry, self.original)
        self.assertEqual(self.backend.terminal, self.original_terminal)
        self.assertFalse(self.engine.baseline.exists())
    def test_first_backup_survives_multiple_applies(self):
        self.engine.apply(PRESETS[2])
        baseline = self.engine.baseline.read_bytes()
        self.engine.apply(PRESETS[1])
        self.assertEqual(self.engine.baseline.read_bytes(), baseline)
        self.assertEqual(self.backend.registry["accent"], self.original["accent"])
        self.engine.restore()
        self.assertEqual(self.backend.registry, self.original)
    def test_missing_values_restored(self):
        self.backend.registry = dict.fromkeys(REGISTRY_KEYS)
        self.backend.terminal = None
        self.engine.apply(PRESETS[0])
        self.engine.restore()
        self.assertTrue(all(v is None for v in self.backend.registry.values()))
        self.assertIsNone(self.backend.terminal)
    def test_failed_registry_rollback(self):
        self.backend.fail = "system_light"
        with self.assertRaises(RecoveryError):
            self.engine.apply(PRESETS[2])
        self.assertEqual(self.backend.registry,self.original)
        self.assertEqual(self.backend.terminal,self.original_terminal)
        self.assertFalse(self.engine.pending.exists())
    def test_failed_terminal_rollback_to_last_theme(self):
        self.engine.apply(PRESETS[1])
        previous = self.backend.registry.copy()
        previous_terminal = self.backend.terminal
        self.backend.fail = "terminal"
        with self.assertRaises(RecoveryError):
            self.engine.apply(PRESETS[2])
        self.assertEqual(self.backend.registry,previous)
        self.assertEqual(self.backend.terminal,previous_terminal)
        self.engine.restore()
        self.assertEqual(self.backend.registry,self.original)
    def test_interrupted_recovery(self):
        self.engine.apply(PRESETS[2])
        before = self.engine._capture()
        self.engine._save_snapshot(self.engine.pending,before)
        self.backend.registry["transparency"] = 0
        self.assertTrue(self.engine.recover_interrupted())
        self.assertEqual(self.backend.registry["transparency"],1)
        self.assertFalse(self.engine.pending.exists())
    def test_pending_blocks_apply(self):
        self.engine._save_snapshot(self.engine.pending,self.engine._capture())
        with self.assertRaises(RecoveryError):
            self.engine.apply(PRESETS[0])
        self.assertEqual(self.backend.registry,self.original)
    def test_corrupt_backup_not_replaced(self):
        self.engine.baseline.write_text("{}")
        with self.assertRaises(ValueError):
            self.engine.apply(PRESETS[0])
        self.assertEqual(self.engine.baseline.read_text(),"{}")
        self.assertEqual(self.backend.registry,self.original)
    def test_restore_failure_retains_backup(self):
        self.engine.apply(PRESETS[2])
        self.backend.fail = "accent"
        with self.assertRaises(RecoveryError):
            self.engine.restore()
        self.assertTrue(self.engine.baseline.exists())
        self.assertTrue(self.engine.restore())
        self.assertEqual(self.backend.registry,self.original)
    def test_inaccessible_config(self):
        self.backend.block = True
        with self.assertRaises(RuntimeError):
            self.engine.apply(PRESETS[0])
        self.assertFalse(self.engine.baseline.exists())
    def test_theme_roundtrip(self):
        out = self.path/"theme.json"
        export_theme(out,PRESETS[3])
        self.assertEqual(import_theme(out),PRESETS[3])
    def test_unknown_field(self):
        with self.assertRaises(ValueError):
            Theme.parse({"regPath":"HKLM"})
    def test_out_of_range(self):
        for item in ({"terminal_opacity":0},{"explorer_opacity":69},{"terminal_opacity":True},{"dark_apps":1},{"accent":"red"}):
            with self.subTest(item=item), self.assertRaises(ValueError):
                Theme.parse(item)
    def test_accent_byte_order(self):
        self.assertEqual(accent_dword("#123456"),0xFF563412)
    def test_terminal_fragment(self):
        p = json.loads(terminal_fragment(PRESETS[0]))["profiles"][0]
        self.assertEqual(p["guid"],TERMINAL_ID)
        self.assertTrue(p["useAcrylic"])
        self.assertEqual(p["opacity"],76)
        self.assertEqual(p["commandline"],"powershell.exe -NoLogo")
    def test_disable_terminal_restores_previous(self):
        self.engine.apply(PRESETS[0])
        self.engine.apply(dataclasses.replace(PRESETS[0],terminal_profile=False))
        self.assertEqual(self.backend.terminal,self.original_terminal)
    def test_oversize_rejected(self):
        p=self.path/"large.json"
        p.write_bytes(b"x"*262145)
        with self.assertRaises(ValueError):
            read_json(p)
    def test_bad_recovery_unknown_key(self):
        snapshot=self.engine._capture()
        snapshot["registry"]["arbitrary"] = 1
        write_json(self.engine.baseline,{"version":1,"snapshot":snapshot})
        with self.assertRaises(ValueError):
            self.engine.restore()
        self.assertEqual(self.backend.registry,self.original)
    def test_idempotent_restore(self):
        self.assertFalse(self.engine.restore())

if __name__ == "__main__":
    unittest.main()
