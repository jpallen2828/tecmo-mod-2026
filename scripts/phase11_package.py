"""Build the one-file Windows application with an explicit distribution profile."""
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
    parser.add_argument('--phase12',action='store_true');parser.add_argument('--phase13',action='store_true');parser.add_argument('--phase131',action='store_true');parser.add_argument('--phase14',action='store_true');parser.add_argument('--celebrations',action='store_true');parser.add_argument('--emulator-executable',type=Path);parser.add_argument('--service-endpoint');parser.add_argument('--allow-unconfigured-online',action='store_true');parser.add_argument('--approved-assets',type=Path);parser.add_argument('--rights-confirmed',action='store_true');parser.add_argument('--full-release',action='store_true',help='Complete one-file build; requires confirmed distribution rights');parser.add_argument('--internal-restricted-test',action='store_true',help='Local technical fixture only; output is not approved for distribution');parser.add_argument('--online-v3',action='store_true',help='Use reviewed v3 runtime policy instead of v2');parser.add_argument('--windows-native-dependencies',type=Path,help='Verified native dependency ZIP for v3');parser.add_argument('--base-rom',type=Path,default=ROOT/'Tecmo Bowl (USA).nes');parser.add_argument('--controller-setup-executable',type=Path,default=ROOT/'builds/phase14/controller-setup-native/Mesen.exe');parser.add_argument('--windows-toolchain',type=Path,default=ROOT/'builds/phase13/toolchain/ucrt64');args=parser.parse_args()
    if args.full_release:
        if args.profile!='private' or not args.rights_confirmed or not args.celebrations or not args.service_endpoint:raise ValueError('Full release requires the complete profile, owner-confirmed rights, celebrations and production endpoint')
        if args.internal_restricted_test:raise ValueError('Internal test cannot be a release')
    if args.celebrations:args.phase14=True
    if args.phase14:args.phase131=True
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
    if args.internal_restricted_test and (args.profile!='public' or not args.revision.startswith('internal-test-')):raise ValueError('Restricted tests must use public profile and an internal-test- revision')
    if args.profile=='public' and (not args.approved_assets or not (args.rights_confirmed or args.internal_restricted_test)):
        raise ValueError('Public packaging requires a separately rights-cleared patch/graphics bundle and --rights-confirmed; current artwork rights are unresolved')
    if not args.revision.replace('-','').isalnum():raise ValueError('Revision must contain letters, digits or hyphens')
    out=ROOT/('builds/release' if args.full_release else ('builds/phase14' if args.phase14 else ('builds/phase13.1' if args.phase131 else ('builds/phase13' if args.phase13 else ('builds/phase12' if args.phase12 else 'builds/phase11')))))/args.revision
    if out.exists():raise ValueError('Build revision already exists; choose a new one')
    inputs=out/'inputs';inputs.mkdir(parents=True,exist_ok=False)
    if args.internal_restricted_test:(out/'NOT_FOR_DISTRIBUTION.txt').write_text('Restricted private fixture. Artwork and patch rights are NOT cleared. Never publish or upload.\n')
    rom=ROOT/'builds/branding-uniforms'/ROM_NAME;emulator=(ROOT/'builds/phase14/mesen-native/Mesen.exe' if args.phase14 else (ROOT/'builds/phase13/mesen-native/Mesen.exe' if args.phase13 else ROOT/'tools/mesen/Mesen.exe'))
    if args.emulator_executable:
        if not args.phase14:raise ValueError('Custom emulator requires phase 14 packaging')
        emulator=args.emulator_executable.resolve()
    graphics_root='builds/appearance-2026/integrated' if args.celebrations else ('builds/phase14/title-v3' if args.phase14 else 'builds/branding-uniforms')
    pack=ROOT/graphics_root/'HdPacks/tecmo2026-branding-uniforms'
    pack_manifest=json.loads((ROOT/graphics_root/('graphics-manifest.json' if args.phase14 else 'manifest.json')).read_text())
    if digest(rom.read_bytes())!=ROM_SHA:raise ValueError('Wrong verified ROM')
    emulator_hash=digest(emulator.read_bytes())
    if not args.phase13 and emulator_hash!=EMULATOR_SHA:raise ValueError('Wrong MesenCE executable')
    files={}
    if args.profile=='private':
        files['runtime/Mesen.exe']=emulator
        if args.phase14:files['runtime/MesenControllerSetup.exe']=args.controller_setup_executable
        files['game/'+ROM_NAME]=rom
        if args.phase12 or args.phase13:
            from app.phase12.playbooks import extract_library,LIBRARY_SHA,MASTER_SHA,METADATA_SHA
            library=extract_library(args.base_rom.read_bytes())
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
        ui_names=['emblem-512.png']+[f'helmets/{team}.png' for team in ('DEN','BUF','JAX','NYJ','CIN','BAL','SF','SEA','CHI','DET','GB','MIN')]+[f'plays/{book}-{play}.png' for book in range(12) for play in range(4)]+[f'sounds/{name}.wav' for name in ('back','confirm','error','move')]
        # Names are taken from the actual Phase 14 inventory, not guessed paths.
        if args.phase14:
            ui_root=ROOT/'assets/phase14'
            ui_names=['emblem-512.png']+[p.relative_to(ui_root).as_posix() for d in ('helmets','plays','sounds') for p in sorted((ui_root/d).glob('*')) if p.is_file()]
            if len(ui_names)!=65:raise ValueError('Incomplete frontend asset inventory')
            required|={'frontend/'+name for name in ui_names}
        with zipfile.ZipFile(args.approved_assets) as z:
            if len(z.namelist())!=len(set(z.namelist())) or set(z.namelist())!=required:raise ValueError('Rights-cleared bundle inventory is incorrect')
            if sum(i.file_size for i in z.infolist())>100*1024*1024:raise ValueError('Asset bundle exceeds maximum size')
            for name in z.namelist():
                safe_member(name);data=z.read(name)
                if name.startswith('frontend/'):
                    target=inputs/'public-frontend'/name[len('frontend/'):];target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
                else:
                    if name!='game/patch.json' and digest(data)!=pack_manifest['files'][Path(name).name]:raise ValueError('Unexpected graphics asset')
                    files[name]=data
        patch=json.loads(files['game/patch.json'])
        prepare_from_base(args.base_rom,patch,out/'builds'/'patch-validation.nes')
        if args.phase13:
            files['runtime/Mesen.exe']=emulator
            if args.phase14:files['runtime/MesenControllerSetup.exe']=args.controller_setup_executable
            from app.phase12.playbooks import MASTER_SHA,METADATA_SHA
            for name,path,expected in [('rb2-metadata.json',ROOT/'data/rosters/phase12/rb2-metadata.json',METADATA_SHA),('approved-264.json',ROOT/'data/ratings/phase9/approved-264.json',MASTER_SHA)]:
                if digest(path.read_bytes())!=expected:raise ValueError('Approved roster identity mismatch')
                files['runtime/phase12/'+name]=path
    v3_inventory=None
    if args.online_v3:
        if args.profile!='private' or not args.phase13 or not args.windows_native_dependencies:raise ValueError('Windows v3 requires complete private inputs and verified native dependencies')
        from app.phase13.windows_runtime_v3 import verified_windows_runtime
        binaries,v3_inventory,_=verified_windows_runtime(emulator,args.windows_native_dependencies)
        for name,data in binaries.items():files['runtime/'+name]=data
    licensefile=ROOT/'licenses/MesenCE-GPL-3.0.txt';files['runtime/licenses/Mesen-GPL-3.0.txt']=licensefile
    files['runtime/licenses/Python-LICENSE.txt']=Path(sys.base_prefix)/'LICENSE.txt'
    files['runtime/licenses/Tcl-LICENSE.txt']=ROOT/'licenses/TCL-8.6-LICENSE.txt'
    files['runtime/licenses/Tk-LICENSE.txt']=Path(sys.base_prefix)/'tcl/tk8.6/license.terms'
    if args.phase13:
        webdist=importlib.metadata.distribution('websockets')
        weblicense=next(f for f in webdist.files if str(f).endswith('.dist-info/LICENSE'))
        files['runtime/licenses/WebSockets-LICENSE.txt']=Path(webdist.locate_file(weblicense))
        files['runtime/licenses/MinGW-Winpthreads-LICENSE.txt']=args.windows_toolchain/'share/licenses/libwinpthread/COPYING'
        files['runtime/licenses/GCC-Runtime-LICENSE.txt']=args.windows_toolchain/'share/licenses/gcc-libs/COPYING.RUNTIME'
    if args.full_release:
        pillow=importlib.metadata.distribution('pillow')
        pillow_license=next(f for f in pillow.files if str(f).endswith('.dist-info/licenses/LICENSE'))
        files['runtime/licenses/Pillow-LICENSE.txt']=Path(pillow.locate_file(pillow_license))
        notices=ROOT/'licenses/phase15'
        if not (notices/'DEPENDENCY-INVENTORY.md').is_file():raise ValueError('Missing dependency-license inventory')
        for notice in notices.rglob('*'):
            if notice.is_file():files['runtime/licenses/phase15/'+notice.relative_to(notices).as_posix()]=notice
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
    if args.phase14:
        ui_root=inputs/'public-frontend' if args.profile=='public' else ROOT/'assets/phase14'
        names=['emblem-512.png']+[p.relative_to(ui_root).as_posix() for d in ('helmets','plays','sounds') for p in sorted((ui_root/d).glob('*')) if p.is_file()]
        if len(names)!=65:raise ValueError('Incomplete presentation assets')
        manifest['frontend_assets']={name:digest((ui_root/name).read_bytes()) for name in names}
    if args.online_v3:
        from app.phase13.compatibility_v3 import APPROVED_RUNTIMES,PROTOCOL_V3,runtime_identity
        inventory=v3_inventory
        if not args.phase13 or (emulator_hash,runtime_identity(inventory)) not in APPROVED_RUNTIMES.get('windows-x64',set()):
            raise ValueError('Windows v3 runtime has not been reviewed and approved')
        manifest.update(online_protocol=PROTOCOL_V3,runtime_platform='windows-x64',runtime_executable='Mesen.exe',runtime_inventory=inventory)
    if args.profile=='public' and args.phase13:manifest['derive_playbooks']=True
    if args.internal_restricted_test:manifest['release_eligible']=False
    if args.full_release:manifest['distribution']='owner-authorized-complete-package'
    (inputs/'version-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    if args.phase14:
        import shutil
        shutil.copyfile(ROOT/'assets/phase14/app.ico',inputs/'app.ico')
    else:icon(inputs/'app.ico')
    version_file=inputs/'windows-version.txt'
    version_file.write_text("""VSVersionInfo(ffi=FixedFileInfo(filevers=(1,4,0,0), prodvers=(1,4,0,0), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0,0)), kids=[StringFileInfo([StringTable('040904B0',[StringStruct('CompanyName','Tecmo Mod contributors'),StringStruct('FileDescription','Tecmo Mod 2026'),StringStruct('FileVersion','1.4.0'),StringStruct('InternalName','Tecmo Mod 2026'),StringStruct('OriginalFilename','Tecmo-Mod-2026-Windows-x64.exe'),StringStruct('ProductName','Tecmo Mod 2026'),StringStruct('ProductVersion','1.4.0')])]),VarFileInfo([VarStruct('Translation',[1033,1200])])])""",encoding='utf8')
    command=[sys.executable,'-m','PyInstaller','--noconfirm','--onefile','--windowed',
             '--name','Tecmo Mod 2026','--icon',str(inputs/'app.ico'),'--version-file',str(version_file),
             '--distpath',str(out/'dist'),'--workpath',str(out/'work'),'--specpath',str(out),
             '--paths',str(ROOT),'--paths',str(ROOT/'scripts'),
             '--add-data',str(bundle)+';.', '--add-data',str(inputs/'version-manifest.json')+';.',
             '--add-data',str(inputs/'app.ico')+';.',str(ROOT/'scripts/phase11_entry.py')]
    if args.phase14:
        command[1:1]=[]
        for directory in ('helmets','plays','sounds'):
            command[-1:-1]=['--add-data',str(ui_root/directory)+';phase14/'+directory]
        command[-1:-1]=['--add-data',str(ui_root/'emblem-512.png')+';phase14']
    env=os.environ.copy()
    if args.phase13:
        env['TCL_LIBRARY']=str(Path(sys.base_prefix)/'tcl/tcl8.6')
        env['TK_LIBRARY']=str(Path(sys.base_prefix)/'tcl/tk8.6')
    subprocess.run(command,cwd=ROOT,check=True,env=env)
    dest=out/'dist/Tecmo Mod 2026.exe'
    if args.internal_restricted_test or args.full_release:
        renamed=dest.with_name('Tecmo-Mod-2026-Windows-x64.exe' if args.full_release else 'INTERNAL-RESTRICTED-TEST.exe');dest.rename(renamed);dest=renamed
    print(json.dumps({'exe':str(dest),'sha256':digest(dest.read_bytes()),'payload_sha256':manifest['payload_sha256'],
                      'profile':('OWNER-AUTHORIZED COMPLETE RELEASE CANDIDATE' if args.full_release else ('INTERNAL RESTRICTED TEST: NOT FOR DISTRIBUTION' if args.internal_restricted_test else ('PRIVATE: do not publish' if args.profile=='private' else 'Public profile requires verified rights and corresponding source')))},indent=2))
if __name__=='__main__':main()
