import hashlib
import io
import json
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from glassos.shellglass import (EXPLORER,TASKBAR,compatibility,explorer_config,taskbar_config,
    select_asset,extract_archive,prepare_provider,verify_provider,prepare_explorer_configuration,
    restore_explorer_configuration)

def pe():
    b=bytearray(256); b[:2]=b"MZ";struct.pack_into("<I",b,60,128)
    b[128:134]=b"PE\0\0\x64\x86"
    return bytes(b)

def zip_bytes(files):
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w") as archive:
        for n,value in files.items():archive.writestr(n,value)
    return b.getvalue()

def release(provider, data):
    return {"tag_name":provider.version,"draft":False,"prerelease":False,
        "assets":[{"name":provider.asset,"browser_download_url":f"https://github.com/{provider.repository}/releases/download/{provider.version}/{provider.asset}",
                   "digest":"sha256:"+hashlib.sha256(data).hexdigest(),"size":len(data)}]}

class ShellTests(unittest.TestCase):
    def test_exact_user_build_experimental(self):
        self.assertEqual(compatibility(26300,10253,"AMD64")[0],"experimental")
        self.assertIn("26300.10253",compatibility(26300,10253,"AMD64")[1])
    def test_unknown_build_blocked(self):
        for build,machine in ((99999,"AMD64"),(19045,"AMD64"),(26300,"ARM64")):
            self.assertEqual(compatibility(build,0,machine)[0],"blocked")
    def test_explorer_real_background_modes(self):
        self.assertIn(b"effect=3",explorer_config("clear-blur",70))
        self.assertIn(b"effect=1",explorer_config("acrylic",70))
        self.assertIn(b"clearWinUIBg=true",explorer_config("mica",70))
    def test_taskbar_background_modes(self):
        c=taskbar_config("clear",30,"#132543",10)
        self.assertEqual(c["desktop_appearance"]["color"],"#00000000")
        self.assertEqual(c["battery_saver_appearance"]["accent"],"normal")
        self.assertEqual(taskbar_config("blur",128,"#112233",18)["desktop_appearance"]["color"],"#11223380")
    def test_reject_invalid_options(self):
        for args in (("bad",0,"#132543"),("mica",True,"#132543"),("clear-blur",256,"#132543")):
            with self.assertRaises(ValueError):explorer_config(*args)
        with self.assertRaises(ValueError):taskbar_config("clear",0,"#bad",4)
        with self.assertRaises(ValueError):taskbar_config("clear",0,"#112233",51)
    def test_missing_digest_blocked(self):
        r=release(EXPLORER,b"x");r["assets"][0]["digest"]=None
        with self.assertRaises(ValueError):select_asset(EXPLORER,r)
    def test_mismatched_release_blocked(self):
        r=release(EXPLORER,b"x");r["tag_name"]="latest"
        with self.assertRaises(ValueError):select_asset(EXPLORER,r)
    def test_wrong_url_blocked(self):
        r=release(EXPLORER,b"x");r["assets"][0]["browser_download_url"]="https://example.org/x.zip"
        with self.assertRaises(ValueError):select_asset(EXPLORER,r)
    def test_archive_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("../evil.dll","/bad.dll","C:/bad.dll","foo\\..\\bad.dll","NUL.dll"):
                with self.subTest(name=name),self.assertRaises(ValueError):
                    archive = zip_bytes({name.replace(chr(92), "/"):b"x"})
                    if chr(92) in name:
                        archive = archive.replace(name.replace(chr(92), "/").encode(), name.encode())
                    extract_archive(io.BytesIO(archive),Path(tmp))
    def test_windows_directory_separators(self):
        raw=zip_bytes({"assets/icon.ico":b"icon"}).replace(b"assets/icon.ico",b"assets"+bytes([92])+b"icon.ico")
        with tempfile.TemporaryDirectory() as tmp:
            extract_archive(io.BytesIO(raw),Path(tmp))
            self.assertEqual((Path(tmp)/"assets/icon.ico").read_bytes(),b"icon")
    def test_archive_duplicate_case(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            extract_archive(io.BytesIO(zip_bytes({"a.dll":b"x","A.dll":b"x"})),Path(tmp))
    def test_full_prepare_and_cache_verification(self):
        data=zip_bytes({"Release/ExplorerBlurMica.dll":pe(),"Release/config.ini":b"old","Release/register.cmd":b"publisher"})
        meta=release(EXPLORER,data)
        fake=lambda u:io.BytesIO(json.dumps(meta).encode() if "api.github.com" in u else data)
        with tempfile.TemporaryDirectory() as tmp:
            dll=prepare_provider(EXPLORER,tmp,fake)
            self.assertEqual(dll.name,EXPLORER.binary)
            path=prepare_explorer_configuration(dll,"clear-blur",60,"#132543")
            self.assertIn(b"effect=3",path.read_bytes())
            self.assertTrue(restore_explorer_configuration(dll))
            self.assertEqual(path.read_bytes(),b"old")
            self.assertEqual(prepare_provider(EXPLORER,tmp,fake),dll)
            dll.write_bytes(b"modified")
            with self.assertRaises(ValueError):prepare_provider(EXPLORER,tmp,fake)
    def test_corrupt_download_rejected(self):
        good=zip_bytes({"TranslucentTB.exe":pe()})
        meta=release(TASKBAR,good)
        fake=lambda u:io.BytesIO(json.dumps(meta).encode() if "api.github.com" in u else bytes(len(good)))
        with tempfile.TemporaryDirectory() as tmp,self.assertRaises(ValueError):
            prepare_provider(TASKBAR,tmp,fake)
    def test_untracked_dll_rejected(self):
        data=zip_bytes({"TranslucentTB.exe":pe()});meta=release(TASKBAR,data)
        fake=lambda u:io.BytesIO(json.dumps(meta).encode() if "api.github.com" in u else data)
        with tempfile.TemporaryDirectory() as tmp:
            exe=prepare_provider(TASKBAR,tmp,fake)
            (exe.parent/"unknown.dll").write_bytes(pe())
            with self.assertRaises(ValueError):verify_provider(TASKBAR,exe.parent)

if __name__=="__main__":unittest.main()
