"""Local-only wallpaper sampling and guarded Explorer profile updates."""
import os
from pathlib import Path

from .shellglass import explorer_config, sha256_file, prepare_explorer_configuration

def wallpaper_key():
    from .windows import SPI, C
    buf=C.create_unicode_buffer(32768)
    if not SPI(0x73,len(buf),buf,0):
        return None
    return local_key(buf.value)

def local_key(path):
    if not path or str(path).startswith(("//",chr(92)*2)):
        return None
    try:
        p=Path(path)
        if not p.is_absolute() or not p.is_file():
            return None
        info=p.stat()
        return (str(p),info.st_mtime_ns,info.st_size)
    except (OSError,ValueError):
        return None

def sample(key):
    if not key or key[2]>64*1024*1024:
        return None
    from PIL import Image,ImageOps
    try:
        with Image.open(key[0]) as source:
            if source.width*source.height>48000000:
                return None
            source.thumbnail((1600,1000))
            return ImageOps.exif_transpose(source).convert("RGB")
    except (OSError,ValueError,Image.DecompressionBombError):
        return None

def adaptive_tint(image,light=False):
    # Bright photos need a darker overlay behind white Explorer labels.
    brightness=image.convert('L').resize((1,1)).getpixel((0,0))
    return 56+round(106*((255-brightness) if light else brightness)/255)

def registered_paths():
    """Read COM paths without loading any extension or accessing remote files."""
    import winreg
    result=set()
    with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,"CLSID") as root:
        for i in range(winreg.QueryInfoKey(root)[0]):
            try:
                key=winreg.EnumKey(root,i)
                with winreg.OpenKey(root,key+r"\InprocServer32") as server:
                    name,kind=winreg.QueryValueEx(server,None)
                if kind not in (winreg.REG_SZ,winreg.REG_EXPAND_SZ):
                    continue
                name=os.path.expandvars(name.strip('"'))
                if not name.startswith(('\\','//')) and Path(name).name.lower()=='explorerblurmica.dll' and Path(name).is_absolute():
                    result.add(Path(name))
            except OSError:
                continue
    return sorted(result)

class Sync:
    """Stop on external edits. Preserve the first backup across updates."""
    def __init__(self,binary,material,expected):
        self.binary=Path(binary)
        self.expected=expected
        self.material=material
        self.previous=None

    def apply(self,tint):
        if sha256_file(self.binary)!=self.expected:
            raise ValueError("Explorer extension changed. Check setup again.")
        path=self.binary.parent/'config.ini'
        if self.previous is not None and (not path.exists() or path.read_bytes()!=self.previous):
            raise ValueError("Settings changed outside GlassOS. Sync stopped.")
        data=explorer_config(self.material,tint)
        if data==self.previous:
            return False
        prepare_explorer_configuration(self.binary,self.material,tint,'#132543')
        self.previous=data
        return True
