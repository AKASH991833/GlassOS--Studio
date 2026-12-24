"""CI-only opt-in probe: validate pinned publisher archives without executing them."""
import tempfile
from glassos.shellglass import EXPLORER,TASKBAR,prepare_provider
from pathlib import Path
from glassos.core import read_json
failed=[]
with tempfile.TemporaryDirectory() as tmp:
    for p in (EXPLORER,TASKBAR):
        try:
            binary=prepare_provider(p,tmp)
            meta=read_json(Path(tmp)/f"{p.key}-{p.version}"/"glassos-provider.json")
            print(f"{p.name} {p.version} verified archive {meta['archive_sha256']} ({binary.name}); not executed.")
        except Exception as e:
            print(f"{p.name} {p.version} blocked: {e}")
            failed.append(p.name)
if failed:
    raise SystemExit("Provider probe incomplete: "+", ".join(failed))
