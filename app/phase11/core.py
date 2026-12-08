"""Settings, verified private resource preparation and emulator lifecycle."""
from __future__ import annotations
import dataclasses
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
import zipfile

APP_VERSION='1.6.0'
GAME_VERSION='2026-playbooks-1'
BASE_SHA='9ca84d709f96fa50ceaa4b3bdc36ff63f7d711c31a596937c8c70797a8df729f'
ROM_SHA='8e2690bab1ab63152ed187be02a16e74f2d82a95ed3ba692b98d3347ac4df971'
ROM_NAME='tecmo2026-branding-uniforms.nes'
EMULATOR_SHA='8ef403d6b9af32075416193914d7993ce8480b347fe1f20a0cfd9815374933e7'
EMULATOR_ZIP_SHA='c19e10b3b3865eb0e86e4d01bf09a5027a4452081c04b5bd5b6cbbf76e346fd6'
EMULATOR_URL='https://github.com/nesdev-org/MesenCE/releases/download/2.2.1/Mesen_2.2.1_Windows.zip'
DEFAULTS={'fullscreen':True,'integer_scale':True,'aspect':'NoStretching',
          'volume':100,'mute':False,'enhanced_graphics':True,'menu_sounds':True}

def digest(data: bytes)->str:return hashlib.sha256(data).hexdigest()

def atomic_write(path:Path,data:bytes):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='.tecmo-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.unlink(name)

def resource_root()->Path:
    return Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))

def app_home()->Path:
    if sys.platform=='darwin':
        return Path.home()/'Library'/'Application Support'/'Tecmo Mod 2026'
    return Path(os.environ.get('LOCALAPPDATA',str(Path.home()/'AppData/Local')))/'Tecmo Mod 2026'


def normalize_settings(value):
    if not isinstance(value,dict):raise ValueError('Settings must be an object')
    result=DEFAULTS.copy()
    for key,default in DEFAULTS.items():
        if key not in value:continue
        val=value[key]
        if type(default) is bool and type(val) is not bool:raise ValueError(f'Invalid {key}')
        if key=='volume' and (type(val) is not int or not 0<=val<=100):raise ValueError('Volume must be 0–100')
        if key=='aspect' and val not in ('NoStretching','Standard','Auto'):raise ValueError('Invalid aspect ratio')
        result[key]=val
    return result

class SettingsStore:
    def __init__(self,home:Path):self.path=home/'settings.json';self.warning=None
    def load(self):
        if not self.path.exists():return DEFAULTS.copy()
        try:return normalize_settings(json.loads(self.path.read_text(encoding='utf-8-sig')))
        except (OSError,ValueError,TypeError):
            self.warning='Settings could not be read; defaults are in use until saved.'
            return DEFAULTS.copy()
    def save(self,value):
        clean=normalize_settings(value);atomic_write(self.path,(json.dumps(clean,indent=2)+'\n').encode());return clean

def runtime_for_manifest(home:Path,manifest:dict)->Path:
    identity=manifest.get('emulator_sha256',EMULATOR_SHA)
    if manifest.get('online_protocol')=='tecmo-online-v3' and manifest.get('runtime_inventory'):
        # macOS apphosts can be identical while their managed emulator or
        # native core differs. Isolate every v3 runtime by its full inventory.
        from app.phase13.compatibility_v3 import runtime_identity
        identity=runtime_identity(manifest['runtime_inventory'])
        if manifest.get('runtime_platform')=='windows-x64':
            # Upgrade away from the shared v1.5 runtime, which a still-running
            # controller setup process may have loaded with a different DLL.
            identity=digest(('isolated-windows-runtime-v1:'+identity).encode('ascii'))
    if not isinstance(identity,str) or len(identity)!=64 or any(c not in '0123456789abcdef' for c in identity):
        raise ResourceError('Invalid emulator identity')
    return home/'runtime'/('mesen-2.2.1-'+identity)

def previous_runtime(home:Path)->Path:
    root=home/'runtime'
    try:
        name=json.loads((root/'current-runtime.json').read_text(encoding='utf8'))['name']
        if isinstance(name,str) and name.startswith('mesen-2.2.1-') and len(name)==len('mesen-2.2.1-')+64 and all(c in '0123456789abcdef' for c in name[len('mesen-2.2.1-'):]):
            return root/name
    except (OSError,ValueError,TypeError,KeyError):pass
    return root/'mesen-2.2.1'

def runtime_settings_path(home:Path,manifest:dict)->Path:
    target=runtime_for_manifest(home,manifest)/'settings.json'
    return target if target.is_file() else previous_runtime(home)/'settings.json'

def migrate_runtime_settings(source:Path,target:Path):
    src=source/'settings.json';dst=target/'settings.json'
    if not src.is_file() or source==target:return
    raw=src.read_bytes()
    if dst.exists():
        # A runtime may already exist when the user switches between builds.
        # Carry forward only the latest NES input configuration, leaving that
        # runtime's other settings and the source profile untouched.
        try:
            old=json.loads(raw.decode('utf-8-sig'));new=json.loads(dst.read_text(encoding='utf-8-sig'))
            if not isinstance(old,dict) or not isinstance(new,dict):raise ValueError('Invalid settings')
            source_nes=old.get('Nes',{});target_nes=new.get('Nes',{})
            if not isinstance(source_nes,dict) or not isinstance(target_nes,dict):raise ValueError('Invalid NES settings')
            names=('Port1','Port2','Port1A','Port1B','Port1C','Port1D','ExpPort','ExpPortA','ExpPortB','ExpPortC','ExpPortD','MapperInput')
            changes={name:source_nes[name] for name in names if name in source_nes and target_nes.get(name)!=source_nes[name]}
            if changes:
                new.setdefault('Nes',{}).update(changes)
                atomic_write(dst,(json.dumps(new,indent=2)+'\n').encode('utf8'))
        except (OSError,ValueError,TypeError,AttributeError) as exc:
            raise ResourceError('Could not preserve controller settings between emulator versions; existing settings were not replaced.') from exc
        return
    try:
        config=json.loads(raw.decode('utf-8-sig'))
        prefs=config.setdefault('Preferences',{})
        if isinstance(prefs,dict):
            for key,folder in (('SaveData','Saves'),('SaveState','SaveStates')):
                if not prefs.get('Override'+key+'Folder',False):
                    prefs['Override'+key+'Folder']=True
                    prefs[key+'Folder']=str((source/folder).resolve())
        raw=(json.dumps(config,indent=2)+'\n').encode('utf8')
    except (ValueError,TypeError,AttributeError):pass
    atomic_write(dst,raw)

def has_saved_controller_mapping(home:Path)->bool:
    """Recognize usable legacy NES bindings without changing them."""
    try:
        config=json.loads((previous_runtime(home)/'settings.json').read_text(encoding='utf-8-sig'))
        nes=config['Nes']
        for port in ('Port1','Port2'):
            mapping_port=nes.get(port,{})
            for number in range(1,5):
                mapping=mapping_port.get('Mapping'+str(number),{})
                if all(type(mapping.get(key)) is int and mapping[key]>0 for key in ('A','B','Up','Down','Left','Right','Start','Select')):
                    return True
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        pass
    return False

def migrate_recent_staging_controls(home:Path,source:Path,target:Path):
    """Carry a newer, complete staging setup into a newly installed runtime."""
    stage=home/'local-netplay-staging';stage_runtime=previous_runtime(stage)
    stage_file=stage_runtime/'settings.json';source_file=source/'settings.json'
    try:
        if not stage_file.is_file() or not has_saved_controller_mapping(stage):return
        if source_file.is_file() and stage_file.stat().st_mtime_ns<=source_file.stat().st_mtime_ns:return
        migrate_runtime_settings(stage_runtime,target)
    except OSError as exc:
        raise ResourceError('Could not read existing controller settings; they were not replaced.') from exc

def needs_controller_onboarding(home:Path,settings_path:Path)->bool:
    marker=home/'first-run.json';pending=home/'first-run-pending.json'
    if marker.exists():return False
    if pending.exists():
        try:current=json.loads(pending.read_text(encoding='utf-8')).get('version')==2
        except (OSError,ValueError,TypeError,AttributeError):current=False
        if not current and has_saved_controller_mapping(home):
            atomic_write(marker,b'{"controller_setup":"saved","source":"existing-mapping"}\n')
            return False
        return True
    return not settings_path.exists()

@dataclasses.dataclass(frozen=True)
class MatchConfiguration:
    game_mode:str='native-menu'
    player1_team:str|None=None
    player2_team:str|None=None
    player1_playbook:int|None=None
    player2_playbook:int|None=None
    cpu_participant:int|None=None
    active_roster:str='approved-252'
    game_version:str=GAME_VERSION
    rom_sha256:str=ROM_SHA
    base_sha256:str=BASE_SHA
    prepared_rom_sha256:str|None=None
    emulator_version:str='2.2.1'
    emulator_sha256:str=EMULATOR_SHA
    graphics_manifest_sha256:str|None=None
    playbook_library_sha256:str|None=None

    def canonical(self):
        if self.game_mode not in ('local','cpu','online') or self.player1_team is None or self.player2_team is None or self.player1_playbook is None or self.player2_playbook is None or self.prepared_rom_sha256 is None or self.graphics_manifest_sha256 is None or self.playbook_library_sha256 is None:
            raise ValueError('Match configuration is unresolved')
        return {'schema':'tecmo-match-v1','mode':self.game_mode,
                'participants':[{'team':self.player1_team,'playbook':self.player1_playbook,'controller':1},
                                {'team':self.player2_team,'playbook':self.player2_playbook,'controller':2 if self.game_mode in ('local','online') else None}],
                'cpu_participant':self.cpu_participant,
                'roster_projection':['dual-rb' if b==5 else 'standard' for b in (self.player1_playbook,self.player2_playbook)],
                'base_sha256':self.base_sha256,'branding_sha256':self.rom_sha256,'prepared_rom_sha256':self.prepared_rom_sha256,
                'playbook_library_sha256':self.playbook_library_sha256,'game_version':self.game_version,
                'emulator_version':self.emulator_version,'emulator_sha256':self.emulator_sha256,'graphics_manifest_sha256':self.graphics_manifest_sha256,
                'gameplay_settings':{'region':'NTSC','emulator':'MesenCE','overclock':False,'ram_power_on':'all_zeros','random_mapper_state':False,'random_cpu_ppu_alignment':False,'auto_load_patches':False,'auto_save_state':False,'rewind':False}}

class ResourceError(RuntimeError):pass
class MissingBaseROM(ResourceError):pass

def safe_member(name):
    path=PurePosixPath(name)
    if not name or path.is_absolute() or '..' in path.parts or '\\' in name or ':' in name:
        raise ResourceError('Unsafe bundled resource path')
    return path

def prepare_original_playbooks(runtime:Path,base:Path|None):
    """Derive copyrighted playbook bytes locally from a verified original ROM."""
    from app.phase12.playbooks import extract_library,LIBRARY_SHA
    target=runtime/'phase12'/'playbooks.bin'
    if target.is_file() and digest(target.read_bytes())==LIBRARY_SHA:return target
    if base is None:raise MissingBaseROM('Choose your original Tecmo Bowl (USA) PRG0 ROM to prepare the playbooks.')
    verify_base(base)
    library=extract_library(base.read_bytes())
    if digest(library)!=LIBRARY_SHA:raise ResourceError('The playbook data could not be verified.')
    atomic_write(target,library)
    return target

def requires_original_import(home:Path,manifest:dict)->bool:
    if 'game/patch.json' not in manifest.get('files',{}):return False
    game=home/'builds'/'game'/ROM_NAME
    if not game.is_file() or digest(game.read_bytes())!=ROM_SHA:return True
    if manifest.get('derive_playbooks'):
        from app.phase12.playbooks import LIBRARY_SHA
        library=runtime_for_manifest(home,manifest)/'phase12'/'playbooks.bin'
        if not library.is_file() or digest(library.read_bytes())!=LIBRARY_SHA:return True
    return False

def prepare(home:Path,bundle:Path,manifest:dict,base:Path|None=None):
    if not bundle.is_file():raise ResourceError('The private game resources are missing. Rebuild or import authorized game assets.')
    if digest(bundle.read_bytes())!=manifest.get('payload_sha256'):raise ResourceError('The bundled game resources failed verification.')
    expected=manifest['files']; runtime=runtime_for_manifest(home,manifest); source=previous_runtime(home); game=home/'builds'/'game';runtime.mkdir(parents=True,exist_ok=True);game.mkdir(parents=True,exist_ok=True)
    first_runtime_install=not (runtime/'settings.json').exists()
    migrate_runtime_settings(source,runtime)
    if first_runtime_install and not manifest.get('local_staging_only'):migrate_recent_staging_controls(home,source,runtime)
    patch=None
    with zipfile.ZipFile(bundle) as z:
        members=z.namelist()
        if len(members)!=len(set(members)) or set(members)!=set(expected):raise ResourceError('Resource inventory does not match the manifest')
        for name in members:
            safe_member(name);raw=z.read(name)
            if digest(raw)!=expected[name]:raise ResourceError(f'Bundled resource failed verification: {name}')
            if name=='game/patch.json':
                try:patch=json.loads(raw)
                except (ValueError,TypeError) as exc:raise ResourceError('Bundled patch is invalid') from exc
                continue
            if name=='game/'+ROM_NAME:target=game/ROM_NAME
            elif name.startswith('runtime/'):
                target=runtime.joinpath(*PurePosixPath(name).parts[1:])
            else:raise ResourceError('Unexpected bundled resource')
            if not target.exists() or digest(target.read_bytes())!=expected[name]:atomic_write(target,raw)
    if manifest.get('derive_playbooks'):prepare_original_playbooks(runtime,base)
    rom=game/ROM_NAME
    executable=manifest.get('runtime_executable','Mesen.exe')
    if not isinstance(executable,str):raise ResourceError('Invalid emulator path')
    executable_path=safe_member(executable)
    if not executable_path.parts or 'runtime/'+executable not in expected:
        if executable!='Mesen.exe' or manifest.get('profile')!='public':
            raise ResourceError('Emulator is missing from the resource inventory')
    exe=runtime.joinpath(*executable_path.parts)
    if not rom.exists() and patch is not None:
        if base is None:raise MissingBaseROM('Choose your original Tecmo Bowl (USA) PRG0 ROM to prepare the game.')
        prepare_from_base(base,patch,rom)
    expected_emulator=manifest.get('emulator_sha256',EMULATOR_SHA)
    if manifest.get('profile')=='public' and (not exe.is_file() or digest(exe.read_bytes())!=expected_emulator):
        if expected_emulator!=EMULATOR_SHA:raise ResourceError('The bundled custom emulator is missing or invalid.')
        fetch_emulator(runtime)
    if not rom.is_file() or digest(rom.read_bytes())!=ROM_SHA or not exe.is_file() or digest(exe.read_bytes())!=expected_emulator:
        raise ResourceError('The prepared game or emulator is invalid')
    if sys.platform=='darwin':exe.chmod(exe.stat().st_mode | 0o111)
    atomic_write(home/'runtime'/'current-runtime.json',(json.dumps({'name':runtime.name})+'\n').encode('utf8'))
    return exe,rom,runtime

def fetch_emulator(runtime:Path,opener=None):
    """Future public profile: fetch the pinned official emulator, never trust an unverified archive."""
    if opener is None:
        from urllib.request import urlopen
        opener=urlopen
    try:
        with opener(EMULATOR_URL,timeout=60) as response:archive=response.read(50*1024*1024+1)
        if len(archive)>50*1024*1024 or digest(archive)!=EMULATOR_ZIP_SHA:raise ResourceError('The emulator download failed verification.')
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            if z.namelist()!=['Mesen.exe']:raise ResourceError('The emulator archive has an unexpected inventory.')
            binary=z.read('Mesen.exe')
        if digest(binary)!=EMULATOR_SHA:raise ResourceError('The downloaded emulator failed verification.')
        atomic_write(runtime/'Mesen.exe',binary)
    except (OSError,zipfile.BadZipFile) as exc:raise ResourceError(f'Could not obtain the verified MesenCE emulator: {exc}') from exc
    return runtime/'Mesen.exe'

def translate_settings(runtime:Path,settings:dict):
    cfgfile=runtime/'settings.json';settings=normalize_settings(settings)
    if cfgfile.exists():
        try:
            config=json.loads(cfgfile.read_text(encoding='utf-8-sig'))
            if not isinstance(config,dict):raise ValueError('Invalid emulator settings')
        except (OSError,ValueError,TypeError) as exc:raise ResourceError('The isolated emulator settings are invalid; use Restore defaults.') from exc
    else:config={'Version':'2.2.1','ConfigUpgrade':1}
    for section in ('Video','Audio','Nes','Preferences'):
        if not isinstance(config.get(section,{}),dict):raise ResourceError(f'Invalid emulator {section} settings')
        config.setdefault(section,{})
    config['Video'].update(FullscreenForceIntegerScale=settings['integer_scale'],AspectRatio=settings['aspect'],UseExclusiveFullscreen=False)
    config['Audio'].update(MasterVolume=settings['volume'],EnableAudio=not settings['mute'])
    config['Nes']['EnableHdPacks']=settings['enhanced_graphics']
    config['Nes'].setdefault('Port2',{'Type':'NesController'})
    config['Preferences'].update(SingleInstance=False,AutomaticallyCheckForUpdates=False)
    atomic_write(cfgfile,(json.dumps(config,indent=2)+'\n').encode())
    return cfgfile

def restore_emulator_settings(runtime:Path,settings:dict):
    """Preserve an unreadable profile before recreating its parent-controlled fields."""
    cfg=runtime/'settings.json'
    try:return translate_settings(runtime,settings)
    except ResourceError:
        if cfg.exists():
            import time
            backup=runtime/f'settings.invalid-{time.time_ns()}.json'
            with backup.open('xb') as f:f.write(cfg.read_bytes())
        atomic_write(cfg,b'{"Version":"2.2.1","ConfigUpgrade":1}\n')
        return translate_settings(runtime,settings)

# Mesen's NES input view builds its shortcut list before its usual default
# initialization. These entries have no default bindings; add only missing
# records so existing shortcuts and controller mappings remain untouched.
_NES_SETUP_SHORTCUTS={'FdsSwitchDiskSide':101,'FdsEjectDisk':102,'FdsInsertNextDisk':104,
                      'VsServiceButton':105,'VsServiceButton2':106,'VsInsertCoin1':107,
                      'VsInsertCoin2':108,'VsInsertCoin3':109,'VsInsertCoin4':110}

def ensure_controller_setup_shortcuts(runtime:Path):
    path=runtime/'settings.json'
    try:
        cfg=json.loads(path.read_text(encoding='utf-8-sig'))
        prefs=cfg['Preferences'];shortcuts=prefs.setdefault('ShortcutKeys',[])
        if not isinstance(shortcuts,list) or any(not isinstance(item,dict) for item in shortcuts):raise ValueError('Invalid shortcut list')
        existing={item.get('Shortcut') for item in shortcuts if isinstance(item.get('Shortcut'),(str,int))}
        missing=[name for name,number in _NES_SETUP_SHORTCUTS.items() if name not in existing and number not in existing]
        if missing:
            shortcuts.extend({'Shortcut':name} for name in missing)
            atomic_write(path,(json.dumps(cfg,indent=2)+'\n').encode('utf8'))
    except (OSError,ValueError,TypeError,KeyError) as exc:
        raise ResourceError('Could not prepare emulator controller settings; existing settings were preserved.') from exc

def restore_session_preferences(runtime:Path):
    journal=runtime/'phase12-state-preferences.json'
    if not journal.exists():return
    try:
        saved=json.loads(journal.read_text(encoding='utf8'));cfgfile=runtime/'settings.json';cfg=json.loads(cfgfile.read_text(encoding='utf-8-sig'))
        if set(saved)!={'OverrideSaveStateFolder','SaveStateFolder'} or not isinstance(cfg,dict):raise ValueError('Invalid session preferences journal')
        prefs=cfg.setdefault('Preferences',{})
        if not isinstance(prefs,dict):raise ValueError('Invalid emulator preferences')
        for k,entry in saved.items():
            if not isinstance(entry,dict) or set(entry)!={'present','value'} or type(entry['present']) is not bool:raise ValueError('Invalid session preferences journal')
            if entry['present']:prefs[k]=entry['value']
            else:prefs.pop(k,None)
        atomic_write(cfgfile,(json.dumps(cfg,indent=2)+'\n').encode())
        journal.unlink()
    except (OSError,ValueError,TypeError) as exc:raise ResourceError('Could not restore emulator save-state preferences') from exc

def isolate_session_states(runtime:Path,folder:Path):
    cfgfile=runtime/'settings.json';cfg=json.loads(cfgfile.read_text(encoding='utf-8-sig'));prefs=cfg.setdefault('Preferences',{})
    if not isinstance(prefs,dict):raise ResourceError('Invalid emulator preferences')
    saved={k:{'present':k in prefs,'value':prefs.get(k)} for k in ('OverrideSaveStateFolder','SaveStateFolder')}
    journal=runtime/'phase12-state-preferences.json'
    if journal.exists():raise ResourceError('Previous session preferences have not been restored')
    atomic_write(journal,(json.dumps(saved,indent=2)+'\n').encode())
    folder.mkdir(parents=True,exist_ok=True);prefs.update(OverrideSaveStateFolder=True,SaveStateFolder=str(folder))
    atomic_write(cfgfile,(json.dumps(cfg,indent=2)+'\n').encode())

def command(exe:Path,rom:Path,settings:dict,configure=False,script=None,online_config=None,headless=False):
    args=[str(exe)]
    if configure:return args+['--tecmo-controller-setup']
    if headless:args.extend(['--testRunner','--timeout=180'])
    args.append(str(rom))
    if script is not None:
        if not script.is_file():raise ResourceError('Match startup script is missing')
        args.append(str(script))
    if online_config is not None:
        if not online_config.is_file():raise ResourceError('Online startup configuration is missing')
        args.append('--tecmo-session='+str(online_config))
    if script is not None or online_config is not None:
        args.extend(['--debug.scriptwindow.autostartscriptonload=true','--nes.port2.type=NesController',
                     '--nes.region=ntsc','--nes.overwriteoriginalrom=false','--nes.randomizemapperpoweronstate=false',
                     '--nes.randomizecpuppualignment=false','--nes.rampoweronstate=allzeros',
                     '--nes.ppuextrascanlinesbeforenmi=0','--nes.ppuextrascanlinesafternmi=0',
                     '--preferences.autoloadpatches=false','--preferences.enableautosavestate=false',
                     '--preferences.enablerewind=false'])
        if online_config is not None:args.extend(['--donotsavesettings','--cheats.disableallcheats=true','--emulation.runaheadframes=0','--emulation.emulationspeed='+('300' if headless else '100')])
    if not configure:args.append('--fullscreen')
    return args

def lock_session_file(file,platform=None):
    """Acquire a nonblocking process lock for the lifetime of an open file."""
    platform=os.name if platform is None else platform
    if platform=='nt':
        import msvcrt
        file.seek(0);msvcrt.locking(file.fileno(),msvcrt.LK_NBLCK,1)
    else:
        import fcntl
        fcntl.flock(file.fileno(),fcntl.LOCK_EX | fcntl.LOCK_NB)

def unlock_session_file(file,platform=None):
    platform=os.name if platform is None else platform
    if platform=='nt':
        import msvcrt
        file.seek(0);msvcrt.locking(file.fileno(),msvcrt.LK_UNLCK,1)
    else:
        import fcntl
        fcntl.flock(file.fileno(),fcntl.LOCK_UN)

class GameSession:
    def __init__(self,popen=subprocess.Popen,lockfile:Path|None=None):
        self.process=None;self._popen=popen;self.lockfile=lockfile;self._lock=None;self._runtime=None;self._controller_runtime=None;self._job=None
    def _acquire(self):
        if self.lockfile is None:return
        self.lockfile.parent.mkdir(parents=True,exist_ok=True)
        f=self.lockfile.open('a+b')
        if f.tell()==0:f.write(b'\0');f.flush()
        f.seek(0)
        try:
            lock_session_file(f)
        except OSError as exc:f.close();raise ResourceError('Another Tecmo Mod game session is already running.') from exc
        self._lock=f
    def _release(self):
        lock=self._lock;self._lock=None
        if lock is not None:
            try:
                unlock_session_file(lock)
            finally:lock.close()
    def start(self,exe,rom,runtime,settings,configure=False,script=None,online_config=None,headless=False):
        if self.process is not None and self.poll() is None:raise ResourceError('A game session is already running.')
        if not exe.is_file() or not rom.is_file():raise ResourceError('Game or emulator is missing.')
        self._release();self._acquire()
        try:
            restore_session_preferences(runtime)
            translate_settings(runtime,settings)
            self._runtime=runtime
            if script is not None or online_config is not None:isolate_session_states(runtime,(script.parent if script is not None else rom.parent)/'states')
            setup_exe=runtime/'MesenControllerSetup.exe'
            selected_exe=setup_exe if configure and setup_exe.is_file() else exe
            launch_runtime=runtime
            if configure and setup_exe.is_file():
                # Controller setup embeds a different MesenCore.dll. Give it a
                # separate portable home so it cannot replace the game core.
                launch_runtime=runtime/'controller-setup';launch_runtime.mkdir(parents=True,exist_ok=True)
                selected_exe=launch_runtime/setup_exe.name
                setup_bytes=setup_exe.read_bytes()
                if not selected_exe.is_file() or digest(selected_exe.read_bytes())!=digest(setup_bytes):atomic_write(selected_exe,setup_bytes)
                migrate_runtime_settings(runtime,launch_runtime)
                self._controller_runtime=launch_runtime
            if configure:ensure_controller_setup_shortcuts(launch_runtime)
            self.process=self._popen(command(selected_exe,rom,settings,configure,script,online_config,headless),cwd=str(launch_runtime))
            from . import winjob
            self._job=winjob.attach(self.process)
        except Exception as exc:
            if self._runtime is not None:restore_session_preferences(self._runtime);self._runtime=None
            self._controller_runtime=None
            self._release()
            if isinstance(exc,OSError):raise ResourceError(f'Could not start MesenCE: {exc}') from exc
            raise
        return self.process
    def poll(self):
        value=None if self.process is None else self.process.poll()
        if value is not None:
            runtime=self._runtime;self._runtime=None
            controller_runtime=self._controller_runtime;self._controller_runtime=None
            try:
                if value==42 and runtime is not None and controller_runtime is not None:
                    migrate_runtime_settings(controller_runtime,runtime)
                if runtime is not None:restore_session_preferences(runtime)
            finally:
                self._release()
                from . import winjob
                job=self._job;self._job=None;winjob.close(job)
        return value
    def stop(self):
        process=self.process
        if process is None:
            self._release();return
        if process.poll() is None:
            try:
                process.terminate();process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill();process.wait(timeout=3)
            except OSError:
                if process.poll() is None:raise
        self.poll()

def verify_base(path:Path):
    if not path.is_file() or digest(path.read_bytes())!=BASE_SHA:raise ResourceError('This ROM is not the supported Tecmo Bowl (USA) PRG0 revision.')
    return True

def prepare_from_base(base:Path,patch:dict,destination:Path):
    """Checked fixed-length patching for the future ROM-import workflow."""
    verify_base(base);source=base.read_bytes()
    if patch.get('base_sha256')!=BASE_SHA or patch.get('result_sha256')!=ROM_SHA:
        raise ResourceError('Patch identities do not match the verified game')
    out=bytearray(source);used=set()
    for edit in patch.get('edits',[]):
        try:off=int(edit['offset'],0);old=bytes.fromhex(edit['expected_hex']);new=bytes.fromhex(edit['replacement_hex'])
        except (KeyError,TypeError,ValueError) as exc:raise ResourceError('Invalid patch record') from exc
        if not old or len(old)!=len(new) or off<16 or off+len(old)>len(out) or used.intersection(range(off,off+len(old))):
            raise ResourceError('Invalid or overlapping patch range')
        if source[off:off+len(old)]!=old:raise ResourceError('Patch preimage does not match the supplied ROM')
        used.update(range(off,off+len(old)));out[off:off+len(old)]=new
    if digest(out)!=ROM_SHA:raise ResourceError('Prepared game failed identity verification')
    if destination.resolve()==base.resolve() or 'builds' not in destination.resolve().parts:
        raise ResourceError('Prepared game must be separate from the original and under builds')
    if destination.exists():
        if digest(destination.read_bytes())!=ROM_SHA:raise ResourceError('An unrelated file already occupies the game path')
    else:atomic_write(destination,bytes(out))
    return destination
