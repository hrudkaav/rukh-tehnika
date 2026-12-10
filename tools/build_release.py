"""Build an installable ZIP from a tagged source tree; Python standard library."""
from pathlib import Path
import hashlib
import json
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]
manifest = json.loads((ROOT/'custom_components/family_fitness/manifest.json').read_text())
version = manifest['version']
if not re.fullmatch(r'\d+\.\d+\.\d+(?:-[A-Za-z0-9.]+)?', version):
    raise SystemExit('Invalid manifest version')
out = ROOT/'dist'
out.mkdir(exist_ok=True)
target = out/f'Rukh-TEHNiKA-HA-{version}.zip'
files = []
for folder in ('custom_components', 'docs'):
    files += [p for p in (ROOT/folder).rglob('*') if p.is_file()
              and '__pycache__' not in p.parts and p.suffix not in ('.pyc','.pyo')]
files += [ROOT/'README.md', ROOT/'START-HERE-UA.txt']
with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for p in sorted(files):
        z.write(p,p.relative_to(ROOT).as_posix())
with zipfile.ZipFile(target) as z:
    assert z.testzip() is None
digest = hashlib.sha256(target.read_bytes()).hexdigest()
(out/'SHA256SUMS').write_text(f'{digest}  {target.name}\n')
print(f'{target.name}: {target.stat().st_size} bytes; SHA-256 {digest}')
