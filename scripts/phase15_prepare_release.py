"""Prepare checked release build inputs from an owner-supplied canonical ROM."""
from pathlib import Path
import argparse,json,sys
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from app.phase11.core import prepare_from_base,digest

def verified_graphics_bytes(src,expected):
    raw=src.read_bytes()
    if digest(raw)==expected:return raw
    # Git may normalize this text file to LF on checkout. Accept only the
    # exact CRLF reconstruction recorded in the release manifest.
    if src.name=='hires.txt':
        restored=raw.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
        if digest(restored)==expected:return restored
    raise ValueError('Release graphics identity mismatch: '+src.name)

def main():
    p=argparse.ArgumentParser();p.add_argument('--base',type=Path,required=True);a=p.parse_args()
    assets=root/'release-assets';manifest=json.loads((assets/'graphics-manifest.json').read_text())
    dest=root/'builds/appearance-2026/integrated/HdPacks/tecmo2026-branding-uniforms';dest.mkdir(parents=True,exist_ok=True)
    for name,sha in manifest['files'].items():
        target=dest/name;raw=verified_graphics_bytes(assets/'graphics'/name,sha)
        if target.exists() and digest(target.read_bytes())!=sha:raise ValueError('Existing graphics target differs: '+name)
        if not target.exists():target.write_bytes(raw)
    manifest_dest=dest.parents[1]/'graphics-manifest.json';raw=(assets/'graphics-manifest.json').read_bytes()
    if manifest_dest.exists() and manifest_dest.read_bytes()!=raw:raise ValueError('Existing graphics manifest differs')
    if not manifest_dest.exists():manifest_dest.write_bytes(raw)
    game=root/'builds/branding-uniforms/tecmo2026-branding-uniforms.nes';game.parent.mkdir(parents=True,exist_ok=True)
    prepare_from_base(a.base,json.loads((assets/'game-edits.json').read_text()),game)
    print('Prepared verified game and graphics under builds/')

if __name__=='__main__':main()
