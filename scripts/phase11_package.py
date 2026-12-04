"""Build the private one-file Windows application. Do not publish its output."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile
from PIL import Image,ImageDraw,ImageFont

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from app.phase11.core import ROM_SHA,ROM_NAME,APP_VERSION,GAME_VERSION,EMULATOR_SHA,digest,safe_member,prepare_from_base

def icon(path):
    im=Image.new('RGBA',(256,256),'#08182d');d=ImageDraw.Draw(im)
    d.rounded_rectangle((8,8,248,248),radius=34,fill='#102945',outline='#f47721',width=10)
    d.ellipse((34,86,222,170),fill='#f47721',outline='white',width=5)
    d.line((87,128,169,128),fill='white',width=5)
    for x in (104,120,136,152):d.line((x,116,x,140),fill='white',width=4)
    font=ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf',30);d.text((95,183),'26',font=font,fill='white')
    im.save(path,format='ICO',sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--profile',choices=['private','public'],default='private');parser.add_argument('--revision',default='final')
    parser.add_argument('--phase12',action='store_true');parser.add_argument('--phase13',action='store_true');parser.add_argument('--phase131',action='store_true');parser.add_argument('--service-endpoint');parser.add_argument('--allow-unconfigured-online',action='store_true');parser.add_argument('--approved-assets',type=Path);parser.add_argument('--rights-confirmed',action='store_true');args=parser.parse_args()
    if args.phase131:
        args.phase13=True
        if args.service_endpoint:
            from app.phase13.bridge import validate_production_endpoint
            validate_production_endpoint(args.service_endpoint)
            import asyncio
            from app.phase13.client import RoomClient
            async def verify_service():
                client=await RoomClient.host(args.service_endpoint)
                await client.close()
            asyncio.run(verify_service())
        elif not args.allow_unconfigured_online:raise ValueError('A real deployed WSS endpoint is required; use --allow-unconfigured-online only for an offline preview')
    if (args.phase12 or args.phase13) and args.profile=='public':raise ValueError('Phase 12 public packaging is not implemented')
    if args.profile=='public' and (not args.approved_assets or not args.rights_confirmed):
        raise ValueError('Public packaging requires a separately rights-cleared patch/graphics bundle and --rights-confirmed; current artwork rights are unresolved')
    if not args.revision.replace('-','').isalnum():raise ValueError('Revision must contain letters, digits or hyphens')
    out=ROOT/('builds/phase13.1' if args.phase131 else ('builds/phase13' if args.phase13 else ('builds/phase12' if args.phase12 else 'builds/phase11')))/args.revision
    if out.exists():raise ValueError('Build revision already exists; choose a new one')
    inputs=out/'inputs';inputs.mkdir(parents=True,exist_ok=False)
    rom=ROOT/'builds/branding-uniforms'/ROM_NAME;emulator=(ROOT/'builds/phase13/mesen-native/Mesen.exe' if args.phase13 else ROOT/'tools/mesen/Mesen.exe')
    pack=ROOT/'builds/branding-uniforms/HdPacks/tecmo2026-branding-uniforms';pack_manifest=json.loads((ROOT/'builds/branding-uniforms/manifest.json').read_text())
    if digest(rom.read_bytes())!=ROM_SHA:raise ValueError('Wrong verified ROM')
    emulator_hash=digest(emulator.read_bytes())
    if not args.phase13 and emulator_hash!=EMULATOR_SHA:raise ValueError('Wrong MesenCE executable')
    files={}
    if args.profile=='private':
        files['runtime/Mesen.exe']=emulator
        files['game/'+ROM_NAME]=rom
        if args.phase12 or args.phase13:
            from app.phase12.playbooks import extract_library,LIBRARY_SHA,MASTER_SHA,METADATA_SHA
            library=extract_library((ROOT/'Tecmo Bowl (USA).nes').read_bytes())
            if digest(library)!=LIBRARY_SHA:raise ValueError('Original playbook library mismatch')
            files['runtime/phase12/playbooks.bin']=library
            for name,path,expected in [('rb2-metadata.json',ROOT/'data/rosters/phase12/rb2-metadata.json',METADATA_SHA),('approved-264.json',ROOT/'data/ratings/phase9/approved-264.json',MASTER_SHA)]:
                if digest(path.read_bytes())!=expected:raise ValueError('Phase 12 roster data mismatch')
                files['runtime/phase12/'+name]=path
        for name,expected in pack_manifest['files'].items():
            p=pack/name
            if digest(p.read_bytes())!=expected:raise ValueError(f'Wrong graphics asset {name}')
            files['runtime/HdPacks/tecmo2026-branding-uniforms/'+name]=p
    else:
        required={'game/patch.json'}|{'runtime/HdPacks/tecmo2026-branding-uniforms/'+name for name in pack_manifest['files']}
        with zipfile.ZipFile(args.approved_assets) as z:
            if len(z.namelist())!=len(set(z.namelist())) or set(z.namelist())!=required:raise ValueError('Rights-cleared bundle inventory is incorrect')
            for name in z.namelist():
                safe_member(name);data=z.read(name)
                if name!='game/patch.json' and digest(data)!=pack_manifest['files'][Path(name).name]:raise ValueError('Unexpected graphics asset')
                files[name]=data
        patch=json.loads(files['game/patch.json'])
        prepare_from_base(ROOT/'Tecmo Bowl (USA).nes',patch,out/'builds'/'patch-validation.nes')
    licensefile=ROOT/'tools/mesence-source/LICENSE';files['runtime/licenses/Mesen-GPL-3.0.txt']=licensefile
    files['runtime/licenses/Python-LICENSE.txt']=Path(sys.base_prefix)/'LICENSE.txt'
    files['runtime/licenses/Tcl-LICENSE.txt']=ROOT/'licenses/TCL-8.6-LICENSE.txt'
    files['runtime/licenses/Tk-LICENSE.txt']=Path(sys.base_prefix)/'tcl/tk8.6/license.terms'
    if args.phase13:
        webdist=importlib.metadata.distribution('websockets')
        weblicense=next(f for f in webdist.files if str(f).endswith('.dist-info/LICENSE'))
        files['runtime/licenses/WebSockets-LICENSE.txt']=Path(webdist.locate_file(weblicense))
        files['runtime/licenses/MinGW-Winpthreads-LICENSE.txt']=ROOT/'builds/phase13/toolchain/ucrt64/share/licenses/libwinpthread/COPYING'
        files['runtime/licenses/GCC-Runtime-LICENSE.txt']=ROOT/'builds/phase13/toolchain/ucrt64/share/licenses/gcc-libs/COPYING.RUNTIME'
    distribution=importlib.metadata.distribution('pyinstaller')
    license_entry=next(f for f in distribution.files if str(f).endswith('licenses/COPYING.txt'))
    files['runtime/licenses/PyInstaller-LICENSE.txt']=Path(distribution.locate_file(license_entry))
    contents={name:(p if isinstance(p,bytes) else p.read_bytes()) for name,p in files.items()}
    hashes={name:digest(blob) for name,blob in contents.items()}
    bundle=inputs/'private-payload.zip'
    with zipfile.ZipFile(bundle,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,data in sorted(contents.items()):
            info=zipfile.ZipInfo(name,date_time=(2020,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o600<<16
            z.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
    manifest={'schema':'tecmo-app-manifest-v1','profile':args.profile,'app_version':APP_VERSION,'game_version':GAME_VERSION,
              'rom_sha256':ROM_SHA,'emulator_version':'2.2.1','emulator_source_commit':'20ba206cef5ba207c21203176d02cb9f43dda9fb',
              'emulator_sha256':emulator_hash,'graphics_pack_sha256':pack_manifest['files']['hires.txt'],
              'payload_sha256':digest(bundle.read_bytes()),'files':hashes,
              **({'online_protocol':'tecmo-online-v2','online_endpoint':args.service_endpoint} if args.phase13 else {}),
              'graphics_manifest_sha256':digest(json.dumps(pack_manifest['files'],sort_keys=True,separators=(',',':')).encode())}
    (inputs/'version-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    icon(inputs/'app.ico')
    command=[sys.executable,'-m','PyInstaller','--noconfirm','--onefile','--windowed',
             '--name','Tecmo Mod 2026','--icon',str(inputs/'app.ico'),
             '--distpath',str(out/'dist'),'--workpath',str(out/'work'),'--specpath',str(out),
             '--paths',str(ROOT),'--paths',str(ROOT/'scripts'),
             '--add-data',str(bundle)+';.', '--add-data',str(inputs/'version-manifest.json')+';.',
             '--add-data',str(inputs/'app.ico')+';.',str(ROOT/'scripts/phase11_entry.py')]
    env=os.environ.copy()
    if args.phase13:
        env['TCL_LIBRARY']=str(Path(sys.base_prefix)/'tcl/tcl8.6')
        env['TK_LIBRARY']=str(Path(sys.base_prefix)/'tcl/tk8.6')
    subprocess.run(command,cwd=ROOT,check=True,env=env)
    dest=out/'dist/Tecmo Mod 2026.exe'
    print(json.dumps({'exe':str(dest),'sha256':digest(dest.read_bytes()),'payload_sha256':manifest['payload_sha256'],
                      'profile':'PRIVATE: contains restricted local game assets; do not publish' if args.profile=='private' else 'public profile: rights confirmation and corresponding source obligations remain the packager’s responsibility'},indent=2))
if __name__=='__main__':main()
