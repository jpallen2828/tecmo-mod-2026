"""Build a private macOS development app from verified local inputs.

The generated app contains game data and must not be published. Online v2
supports only the pinned Intel Mac runtime, not released Windows clients.
"""
from __future__ import annotations
import argparse, importlib.metadata, json, os, plistlib, subprocess, sys, tempfile, zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from app.phase11.core import APP_VERSION, GAME_VERSION, ROM_NAME, ROM_SHA, digest, verify_base
from app.phase12.playbooks import extract_library, LIBRARY_SHA, MASTER_SHA, METADATA_SHA

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--base',type=Path,required=True)
    p.add_argument('--mesen-app',type=Path,required=True)
    p.add_argument('--dependencies',type=Path,required=True,help='Dependencies.zip embedded in Mesen.dll')
    p.add_argument('--sdl-license',type=Path,required=True)
    p.add_argument('--revision',required=True)
    a=p.parse_args()
    if sys.platform!='darwin' or os.uname().machine!='x86_64':raise ValueError('This build targets Intel macOS')
    if not a.revision.replace('-','').isalnum():raise ValueError('Invalid revision')
    out=ROOT/'builds'/'macos-private'/a.revision
    out.mkdir(parents=True,exist_ok=False)
    inputs=out/'inputs';inputs.mkdir()
    (out/'PRIVATE-DO-NOT-PUBLISH.txt').write_text('Private development build containing restricted game data. Do not publish.\n')
    runtime=a.mesen_app.resolve()/'Contents'/'MacOS'
    exe=runtime/'Mesen'
    if not exe.is_file() or not (runtime/'Mesen.dll').is_file():raise ValueError('Missing self-contained Mesen app runtime')
    dependency_zip=a.dependencies.read_bytes()
    if dependency_zip not in (runtime/'Mesen.dll').read_bytes():raise ValueError('Mesen dependency archive does not match the app')
    with zipfile.ZipFile(a.dependencies) as deps:
        if len(deps.namelist())!=len(set(deps.namelist())):raise ValueError('Duplicate emulator dependencies')
        for name in ('MesenCore.dylib','libSDL2-2.0.0.dylib'):
            if name not in deps.namelist():raise ValueError('Missing bundled dependency: '+name)
        with tempfile.TemporaryDirectory(prefix='tecmo-macho-') as temp:
            core=Path(temp)/'MesenCore.dylib';core.write_bytes(deps.read('MesenCore.dylib'))
            linked=subprocess.check_output(['otool','-L',str(core)],text=True)
            if '@loader_path/libSDL2-2.0.0.dylib' not in linked:raise ValueError('MesenCore is not linked to bundled SDL2')
    rom=ROOT/'builds'/'branding-uniforms'/ROM_NAME
    if digest(rom.read_bytes())!=ROM_SHA:raise ValueError('Prepared ROM identity mismatch')
    files={}
    for path in sorted(runtime.rglob('*')):
        if path.is_symlink():raise ValueError('Unexpected emulator symlink: '+str(path))
        if path.is_file():files['runtime/'+path.relative_to(runtime).as_posix()]=path.read_bytes()
    with zipfile.ZipFile(a.dependencies) as deps:
        for name in ('MesenCore.dylib','libSDL2-2.0.0.dylib','libHarfBuzzSharp.dylib','libSkiaSharp.dylib'):
            data=deps.read(name);key='runtime/'+name
            if key in files and files[key]!=data:raise ValueError('Conflicting emulator dependency: '+name)
            files[key]=data
    runtime_inventory={name.removeprefix('runtime/'):digest(data) for name,data in files.items()}
    from app.phase13.macos_v2 import EXECUTABLE_SHA256,RUNTIME_SHA256
    from app.phase13.compatibility_v3 import runtime_identity
    if digest(exe.read_bytes())!=EXECUTABLE_SHA256 or runtime_identity(runtime_inventory)!=RUNTIME_SHA256:
        raise ValueError('macOS online runtime does not match the reviewed identity')
    files['game/'+ROM_NAME]=rom.read_bytes()
    verify_base(a.base)
    lib=extract_library(a.base.read_bytes())
    if digest(lib)!=LIBRARY_SHA:raise ValueError('Original playbook identity mismatch')
    files['runtime/phase12/playbooks.bin']=lib
    for name,path,expected in [('rb2-metadata.json',ROOT/'data/rosters/phase12/rb2-metadata.json',METADATA_SHA),('approved-264.json',ROOT/'data/ratings/phase9/approved-264.json',MASTER_SHA)]:
        data=path.read_bytes()
        if name=='rb2-metadata.json' and digest(data)!=expected:
            data=data.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
        if digest(data)!=expected:raise ValueError('Roster data identity mismatch: '+name)
        files['runtime/phase12/'+name]=data
    graphics=ROOT/'builds/appearance-2026/integrated'
    manifest=json.loads((graphics/'graphics-manifest.json').read_text())
    for name,expected in manifest['files'].items():
        data=(graphics/'HdPacks'/ROM_NAME.removesuffix('.nes')/name).read_bytes()
        if digest(data)!=expected:raise ValueError('Graphics data identity mismatch: '+name)
        files['runtime/HdPacks/'+ROM_NAME.removesuffix('.nes')+'/'+name]=data
    for path in sorted((ROOT/'licenses').rglob('*')):
        if path.is_file():files['runtime/licenses/'+path.relative_to(ROOT/'licenses').as_posix()]=path.read_bytes()
    files['runtime/licenses/SDL2-LICENSE.txt']=a.sdl_license.read_bytes()
    files['runtime/licenses/Python-LICENSE.txt']=(Path(sys.base_prefix)/'lib/python3.13/LICENSE.txt').read_bytes()
    for package,suffix in (('pillow','licenses/LICENSE'),('pyinstaller','licenses/COPYING.txt'),('websockets','.dist-info/LICENSE')):
        dist=importlib.metadata.distribution(package)
        license_file=next((f for f in dist.files if str(f).endswith(suffix)),None)
        if license_file is None:raise ValueError('Missing license for '+package)
        files['runtime/licenses/'+package+'-LICENSE.txt']=Path(dist.locate_file(license_file)).read_bytes()
    bundle=inputs/'private-payload.zip'
    with zipfile.ZipFile(bundle,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,data in sorted(files.items()):
            info=zipfile.ZipInfo(name,(2020,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o600<<16
            z.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
    ui=ROOT/'assets/phase14'
    names=['emblem-512.png']+[p.relative_to(ui).as_posix() for d in ('helmets','plays','sounds') for p in sorted((ui/d).glob('*')) if p.is_file()]
    if len(names)!=65:raise ValueError('Incomplete frontend inventory')
    version={'schema':'tecmo-app-manifest-v1','profile':'private','app_version':APP_VERSION,'game_version':GAME_VERSION,
      'rom_sha256':ROM_SHA,'emulator_version':'2.2.1','emulator_source_commit':'20ba206cef5ba207c21203176d02cb9f43dda9fb',
      'emulator_sha256':digest(exe.read_bytes()),'runtime_executable':'Mesen','runtime_platform':'macos-x64','runtime_inventory':runtime_inventory,'graphics_pack_sha256':manifest['files']['hires.txt'],
      'payload_sha256':digest(bundle.read_bytes()),'files':{name:digest(data) for name,data in files.items()},
      'graphics_manifest_sha256':digest(json.dumps(manifest['files'],sort_keys=True,separators=(',',':')).encode()),
      'frontend_assets':{name:digest((ui/name).read_bytes()) for name in names},
      'online_protocol':'tecmo-online-v2','online_endpoint':'wss://tecmo-private-rooms.onrender.com/'}
    (inputs/'version-manifest.json').write_text(json.dumps(version,indent=2)+'\n')
    from PIL import Image
    Image.open(ui/'app.ico').save(inputs/'app.icns',format='ICNS')
    cmd=[sys.executable,'-m','PyInstaller','--noconfirm','--windowed','--onedir',
         '--name','Tecmo Mod 2026','--osx-bundle-identifier','com.tecmomod.tecmo2026',
         '--icon',str(inputs/'app.icns'),'--distpath',str(out/'dist'),'--workpath',str(out/'work'),
         '--specpath',str(out),'--paths',str(ROOT),'--paths',str(ROOT/'scripts'),
         '--add-data',str(bundle)+':.','--add-data',str(inputs/'version-manifest.json')+':.',
         '--add-data',str(ui/'emblem-512.png')+':phase14']
    for directory in ('helmets','plays','sounds'):cmd+=['--add-data',str(ui/directory)+':phase14/'+directory]
    cmd += [str(ROOT/'scripts/phase11_entry.py')]
    subprocess.run(cmd,cwd=ROOT,check=True)
    app=out/'dist'/'Tecmo Mod 2026.app'
    plist=app/'Contents/Info.plist'
    with plist.open('rb') as f:metadata=plistlib.load(f)
    metadata.update(CFBundleShortVersionString=APP_VERSION,CFBundleVersion=APP_VERSION,LSMinimumSystemVersion='12.0',NSHighResolutionCapable=True)
    with plist.open('wb') as f:plistlib.dump(metadata,f)
    subprocess.run(['codesign','--force','--deep','--sign','-',str(app)],check=True)
    subprocess.run(['codesign','--verify','--deep','--strict',str(app)],check=True)
    archive=out/'Tecmo-Mod-2026-macOS-Intel-PRIVATE.zip'
    subprocess.run(['ditto','-c','-k','--sequesterRsrc','--keepParent',str(app),str(archive)],check=True)
    print(json.dumps({'app':str(app),'archive':str(archive),'archive_sha256':digest(archive.read_bytes()),'profile':'private Mac-only online development build'},indent=2))

if __name__=='__main__':main()
