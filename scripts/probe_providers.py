"""CI-only opt-in probe: validate pinned publisher archives without executing them."""
import tempfile
from glassos.shellglass import EXPLORER,TASKBAR,prepare_provider
from pathlib import Path
from glassos.core import read_json
import os, urllib.request
from glassos.shellglass import _open
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None
def fetch(url):
    if url.startswith("https://api.github.com/repos/") and os.getenv("GH_TOKEN"):
        req=urllib.request.Request(url,headers={"Authorization":"Bearer "+os.environ["GH_TOKEN"]})
        return urllib.request.build_opener(NoRedirect()).open(req,timeout=20)
    return _open(url)
failed=[]
with tempfile.TemporaryDirectory() as tmp:
    for p in (EXPLORER,TASKBAR):
        try:
            binary=prepare_provider(p,tmp,fetch)
            meta=read_json(Path(tmp)/f"{p.key}-{p.version}"/"glassos-provider.json")
            print(f"{p.name} {p.version} verified archive {meta['archive_sha256']} ({binary.name}); not executed.")
        except Exception as e:
            print(f"{p.name} {p.version} blocked: {e}")
            failed.append(p.name)
if failed:
    raise SystemExit("Provider probe incomplete: "+", ".join(failed))
