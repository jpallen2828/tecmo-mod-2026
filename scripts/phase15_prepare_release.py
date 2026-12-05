"""Prepare checked release build inputs from an owner-supplied canonical ROM."""
from pathlib import Path
import argparse,json,shutil,sys
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from app.phase11.core import prepare_from_base,digest
p=argparse.ArgumentParser();p.add_argument('--base',type=Path,required=True);a=p.parse_args();assets=root/'release-assets';manifest=json.loads((assets/'graphics-manifest.json').read_text());dest=root/'builds/appearance-2026/integrated/HdPacks/tecmo2026-branding-uniforms';dest.mkdir(parents=True,exist_ok=True)
for name,sha in manifest['files'].items():
 src=assets/'graphics'/name;target=dest/name
 if digest(src.read_bytes())!=sha:raise ValueError('Release graphics identity mismatch: '+name)
 if target.exists() and digest(target.read_bytes())!=sha:raise ValueError('Existing graphics target differs: '+name)
 if not target.exists():shutil.copyfile(src,target)
manifest_dest=dest.parents[1]/'graphics-manifest.json';raw=(assets/'graphics-manifest.json').read_bytes()
if manifest_dest.exists() and manifest_dest.read_bytes()!=raw:raise ValueError('Existing graphics manifest differs')
if not manifest_dest.exists():manifest_dest.write_bytes(raw)
game=root/'builds/branding-uniforms/tecmo2026-branding-uniforms.nes';game.parent.mkdir(parents=True,exist_ok=True);prepare_from_base(a.base,json.loads((assets/'game-edits.json').read_text()),game)
print('Prepared verified game and graphics under builds/')
