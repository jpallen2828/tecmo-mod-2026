"""Build a private production-endpoint candidate from verified local inputs.

Publishing and service rollout are separate steps. Never commit the payload.
"""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.phase11.core import APP_VERSION
from app.phase13.bridge import validate_production_endpoint
from app.phase13.compatibility_v3 import APPROVED_RUNTIMES,PROTOCOL_V3,runtime_identity

def sha(data):return hashlib.sha256(data).hexdigest()

def main():
    p=argparse.ArgumentParser()
    for name in ('bundle','manifest','out'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--endpoint',required=True)
    a=p.parse_args();validate_production_endpoint(a.endpoint)
    platform='windows-x64' if sys.platform=='win32' else 'macos-x64' if sys.platform=='darwin' and os.uname().machine=='x86_64' else None
    if platform is None:raise ValueError('Unsupported candidate platform')
    manifest=json.loads(a.manifest.read_text(encoding='utf8'))
    if manifest.get('profile')!='private' or sha(a.bundle.read_bytes())!=manifest['payload_sha256']:raise ValueError('Invalid private payload')
    with zipfile.ZipFile(a.bundle) as z:
        names=z.namelist()
        if len(names)!=len(set(names)) or set(names)!=set(manifest['files']):raise ValueError('Payload inventory differs')
        for name in names:
            if sha(z.read(name))!=manifest['files'][name]:raise ValueError('Payload file differs: '+name)
    inventory=manifest['runtime_inventory']
    if manifest['runtime_platform']!=platform or any(manifest['files'].get('runtime/'+name)!=value for name,value in inventory.items()):raise ValueError('Runtime inventory differs')
    exe=manifest['runtime_executable'];exe_hash=manifest['emulator_sha256'];identity=runtime_identity(inventory)
    if inventory.get(exe)!=exe_hash or (exe_hash,identity) not in APPROVED_RUNTIMES.get(platform,()):raise ValueError('Runtime is not reviewed')
    own=(platform,exe_hash,identity)
    if not any(own in pair and any(entry[0]!=platform for entry in pair) for pair in APPROVED_RUNTIMES['__combinations__']):raise ValueError('Cross-platform pair is not reviewed')
    manifest.pop('local_staging_only',None);manifest.pop('release_eligible',None)
    manifest.update(app_version=APP_VERSION,online_protocol=PROTOCOL_V3,online_endpoint=a.endpoint,distribution='owner-authorized-complete-package')
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=False);inputs=out/'inputs';inputs.mkdir()
    (inputs/'version-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf8')
    (out/'CANDIDATE-DO-NOT-PUBLISH.txt').write_text('Private candidate. Complete production verification before any publication.\n',encoding='utf8')
    ui=ROOT/'assets/phase14'
    for name,value in manifest['frontend_assets'].items():
        if sha((ui/name).read_bytes())!=value:raise ValueError('Frontend asset differs: '+name)
    sep=';' if platform=='windows-x64' else ':';name='Tecmo Mod 2026'
    cmd=[sys.executable,'-m','PyInstaller','--noconfirm','--windowed','--onefile' if platform=='windows-x64' else '--onedir','--name',name,'--distpath',str(out/'dist'),'--workpath',str(out/'work'),'--specpath',str(out),'--paths',str(ROOT),'--add-data',str(a.bundle.resolve())+sep+'.','--add-data',str(inputs/'version-manifest.json')+sep+'.']
    if platform=='windows-x64':
        cmd+=['--icon',str(ui/'app.ico'),'--add-data',str(ui/'app.ico')+sep+'.']
    else:
        from PIL import Image
        Image.open(ui/'app.ico').save(inputs/'app.icns',format='ICNS')
        cmd+=['--icon',str(inputs/'app.icns'),'--osx-bundle-identifier','com.tecmomod.tecmo2026']
    for item in ('emblem-512.png','helmets','plays','sounds'):
        cmd+=['--add-data',str(ui/item)+sep+('phase14' if item.endswith('.png') else 'phase14/'+item)]
    # LAN encryption adds these runtime dependencies; include their notices in
    # the standalone package without relying on files in the builder's home.
    for package in ('cryptography','cffi','pycparser'):
        dist=importlib.metadata.distribution(package)
        files=[item for item in (dist.files or ()) if 'licenses' in item.parts and item.name.upper().startswith(('LICENSE','COPYING','AUTHORS'))]
        if not files:raise ValueError('Missing dependency license: '+package)
        for item in files:cmd+=['--add-data',str(dist.locate_file(item))+sep+'licenses/lan/'+package]
    cmd+=['--add-data',str(ROOT/'licenses/lan/NOTICE.md')+sep+'licenses/lan']
    cmd.append(str(ROOT/'scripts/phase11_entry.py'));subprocess.run(cmd,cwd=ROOT,check=True)
    if platform=='windows-x64':
        artifact=out/'dist'/(name+'.exe')
    else:
        app=out/'dist'/(name+'.app');plist=app/'Contents/Info.plist'
        with plist.open('rb') as f:metadata=plistlib.load(f)
        metadata.update(CFBundleShortVersionString=APP_VERSION,CFBundleVersion=APP_VERSION,LSMinimumSystemVersion='12.0',NSHighResolutionCapable=True)
        with plist.open('wb') as f:plistlib.dump(metadata,f)
        subprocess.run(['codesign','--force','--deep','--sign','-',str(app)],check=True)
        subprocess.run(['codesign','--verify','--deep','--strict',str(app)],check=True)
        artifact=out/'Tecmo-Mod-2026-macOS-Intel.zip'
        subprocess.run(['ditto','-c','-k','--sequesterRsrc','--keepParent',str(app),str(artifact)],check=True)
    print(json.dumps({'candidate':str(artifact),'sha256':sha(artifact.read_bytes()),'runtime_inventory_sha256':identity},indent=2))

if __name__=='__main__':main()
