import unittest,tempfile
from pathlib import Path
from glassos.wallpaper import Sync,local_key,adaptive_tint,sample
from glassos.shellglass import sha256_file,restore_explorer_configuration
try:
    from PIL import Image
except ImportError:
    Image=None

class WallpaperTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.dll=self.root/'ExplorerBlurMica.dll'
        self.dll.write_bytes(b'test')
        self.ini=self.root/'config.ini'
        self.ini.write_bytes(b'original')
        self.sync=Sync(self.dll,'clear-blur',sha256_file(self.dll))

    def test_restore_first(self):
        self.assertTrue(self.sync.apply(61))
        self.assertFalse(self.sync.apply(61))
        self.sync.apply(142)
        self.assertIn(b'a=142',self.ini.read_bytes())
        self.assertTrue(restore_explorer_configuration(self.dll))
        self.assertEqual(self.ini.read_bytes(),b'original')

    def test_no_external_override(self):
        self.sync.apply(82)
        self.ini.write_bytes(b'user')
        with self.assertRaises(ValueError):self.sync.apply(90)
        self.assertEqual(self.ini.read_bytes(),b'user')

    def test_changed_dll(self):
        self.dll.write_bytes(b'other')
        with self.assertRaises(ValueError):self.sync.apply(80)

    def test_skip_unc(self):
        self.assertIsNone(local_key('//host/share/wall.jpg'))
        self.assertIsNone(local_key(''))
        self.assertIsNone(local_key('relative.jpg'))

    @unittest.skipUnless(Image,'Pillow needed')
    def test_light_dark(self):
        path=self.root/'photo.png'
        Image.new('RGB',(30,30),'white').save(path)
        bright=sample(local_key(path))
        dark=Image.new('RGB',(30,30),'black')
        self.assertGreater(adaptive_tint(bright),adaptive_tint(dark))
        self.assertLess(adaptive_tint(bright,True),adaptive_tint(dark,True))
        self.assertIsNone(sample(local_key(self.ini)))
