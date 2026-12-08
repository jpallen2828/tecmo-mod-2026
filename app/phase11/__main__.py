"""Executable entry point; --self-test executes without opening any windows."""
import argparse
import ctypes as C
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from .core import app_home,resource_root,prepare,translate_settings,SettingsStore,ROM_SHA,APP_VERSION,GAME_VERSION,digest

def headless_graphics(exe,runtime,rom,home):
    # MesenCE's test runner renders its own screen buffer even without a GUI.
    # Compare a deterministic checksum with its real HD-pack switch off/on.
    script=home/'headless-graphics.lua'
    script.write_text('''local frame=0\nfunction tick()\n frame=frame+1\n if frame==1000 then\n  local a=emu.getScreenBuffer()\n  local s=0\n  for i=1,#a do s=(s+(a[i]&0xffffff)*i)%199 end\n  emu.stop(s+1)\n end\nend\nemu.addEventCallback(tick,emu.eventType.endFrame)\n''',encoding='utf8')
    values=[]
    for enabled in ('false','true'):
        result=subprocess.run([str(exe),'--testRunner','--timeout=30','--nes.enableHdPacks='+enabled,str(script),str(rom)],
                              cwd=runtime,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=45,capture_output=True)
        if not 1<=result.returncode<=199:raise RuntimeError(f'MesenCE graphics test failed ({result.returncode})')
        values.append(result.returncode)
    if values[0]==values[1]:raise RuntimeError('Graphics pack did not change the headless MesenCE frame')
    return {'disabled_checksum':values[0],'enabled_checksum':values[1]}

def headless_match_graphics(exe,runtime,rom,home):
    from app.phase12.startup import local_startup
    script=home/'phase12-graphics-gameplay.lua'
    extra="""
function input2()
 local k={}
 if (frame>=1865 and frame<1867) or (frame>=1907 and frame<1909) then k.a=true end
 if frame>=2910 and frame<2912 then k.a=true;k.up=true end
 emu.setInput(k,0,1)
 local a={}
 if frame>=2972 and frame<2974 then a.a=true;a.up=true end
 emu.setInput(a,0,0)
end
function graphics()
 if frame==3240 then
  local a=emu.getScreenBuffer();local s=0
  for i=1,#a do s=(s+(a[i]&0xffffff)*i)%199 end
  emu.stop(s+1)
 end
end
emu.addEventCallback(input2,emu.eventType.inputPolled)
emu.addEventCallback(graphics,emu.eventType.endFrame)
"""
    script.write_text(local_startup('DEN','JAX')+extra,encoding='utf8');values=[]
    for enabled in ('false','true'):
        result=subprocess.run([str(exe),'--testRunner','--timeout=30','--nes.port2.type=NesController','--nes.enableHdPacks='+enabled,str(script),str(rom)],cwd=runtime,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=45,capture_output=True)
        if not 1<=result.returncode<=199:raise RuntimeError(f'Match graphics test failed ({result.returncode})')
        values.append(result.returncode)
    if values[0]==values[1]:raise RuntimeError('Graphics pack did not affect the match gameplay frame')
    return {'disabled_checksum':values[0],'enabled_checksum':values[1]}

def selftest(home,bundle,manifest,base=None,skip_online=False,lan=False):
    import tkinter
    tcl_version=tkinter.Tcl().eval('info patchlevel')
    frontend=manifest.get('frontend_assets',{})
    if frontend:
        for name,expected in frontend.items():
            path=resource_root()/'phase14'/name
            if not path.is_file() or digest(path.read_bytes())!=expected:raise RuntimeError('Presentation assets failed verification')
    exe,rom,runtime=prepare(home,bundle,manifest,base)
    store=SettingsStore(home);v=store.load();v.update(fullscreen=True,volume=42,integer_scale=False)
    store.save(v)
    if store.load()!=v:raise RuntimeError('Settings round trip failed')
    cfg=json.loads(translate_settings(runtime,v).read_text())
    if cfg['Audio']['MasterVolume']!=42 or cfg['Video']['FullscreenForceIntegerScale'] is not False:raise RuntimeError('Emulator settings mismatch')
    # Actual standalone MesenCE --testRunner is console/headless and does not
    # create a GUI. Input is synthetically applied via its documented Lua API.
    lua='''local frame=0\nfunction input()\n  local s=(frame>=60 and frame<62) or (frame>=152 and frame<154) or (frame>=261 and frame<263)\n  emu.setInput({start=s,a=(frame>=214 and frame<216)},0)\nend\nfunction tick()\n  frame=frame+1\n  if frame==1300 then\n    if emu.read(0xb0,emu.memType.nesMemory)==0x11 then emu.stop(0) else emu.stop(9) end\n  end\nend\nemu.addEventCallback(input,emu.eventType.inputPolled)\nemu.addEventCallback(tick,emu.eventType.endFrame)\n'''
    script=home/'headless-probe.lua';script.write_text(lua,encoding='utf8')
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
    r=subprocess.run([str(exe),'--testRunner','--timeout=30',str(script),str(rom)],cwd=runtime,creationflags=flags,timeout=45,capture_output=True)
    if r.returncode!=0:raise RuntimeError(f'MesenCE headless gameplay check failed ({r.returncode})')
    graphics=headless_graphics(exe,runtime,rom,home)
    phase12=None
    if 'runtime/phase12/playbooks.bin' in manifest['files'] or manifest.get('derive_playbooks'):
        from app.phase12.session import prepare_session
        from app.phase12.startup import local_startup
        match,_,config,_=prepare_session(home,rom,runtime,'DEN',3,'JAX',5,'local',manifest['graphics_manifest_sha256'])
        again,_,config2,_=prepare_session(home,rom,runtime,'DEN',3,'JAX',5,'local',manifest['graphics_manifest_sha256'])
        if match.read_bytes()!=again.read_bytes() or config!=config2:raise RuntimeError('Match preparation is not deterministic')
        script=home/'phase12-headless.lua';script.write_text(local_startup('DEN','JAX',True),encoding='utf8')
        result=subprocess.run([str(exe),'--testRunner','--timeout=30','--nes.port2.type=NesController',str(script),str(match)],cwd=runtime,creationflags=flags,timeout=45,capture_output=True)
        if result.returncode!=0:raise RuntimeError(f'Phase 12 matchup startup failed ({result.returncode})')
        cpu_match,_,cpu_config,_=prepare_session(home,rom,runtime,'DEN',3,'JAX',1,'cpu',manifest['graphics_manifest_sha256'])
        script.write_text(local_startup('DEN','JAX',True,True),encoding='utf8')
        cpu_result=subprocess.run([str(exe),'--testRunner','--timeout=30','--nes.port2.type=NesController',str(script),str(cpu_match)],cwd=runtime,creationflags=flags,timeout=45,capture_output=True)
        if cpu_result.returncode!=0:raise RuntimeError(f'Phase 12 CPU startup failed ({cpu_result.returncode})')
        phase12={'match_sha256':digest(match.read_bytes()),'startup_exit':result.returncode,'cpu_startup_exit':cpu_result.returncode,'graphics':headless_match_graphics(exe,runtime,match,home)}
    phase13=None
    if manifest.get('online_protocol') and skip_online:
        phase13={'status':'skipped','reason':'online test explicitly skipped'}
    elif manifest.get('online_protocol'):
        if sys.platform=='win32' and not tcl_version.startswith('8.6.'):raise RuntimeError('Bundled Tcl runtime is unavailable')
        import asyncio
        from app.phase13.selftest import selftest_online
        phase13=asyncio.run(selftest_online(home,bundle,manifest,base,lan=lan))
    return {'frontend_assets_verified':len(frontend),'tcl_version':tcl_version,'phase13':phase13,'phase12':phase12,'status':'passed','application_version':APP_VERSION,'game_version':GAME_VERSION,'rom_sha256':digest(rom.read_bytes()),
            'emulator_exit':r.returncode,'graphics_frame_checksums':graphics,'profile':str(home)}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--self-test',action='store_true');parser.add_argument('--skip-online',action='store_true',help='Skip the network portion of the headless self-test');parser.add_argument('--self-test-lan',action='store_true',help='Use LAN transport for the headless online self-test');parser.add_argument('--home',type=Path);parser.add_argument('--result',type=Path);parser.add_argument('--base',type=Path)
    args=parser.parse_args();resources=resource_root()
    manifest=json.loads((resources/'version-manifest.json').read_text(encoding='utf8'));bundle=resources/'private-payload.zip'
    # A staging runtime may share the executable hash while differing in its
    # native libraries. Never let it replace the installed app's runtime.
    home=args.home or (app_home()/'local-netplay-staging' if manifest.get('local_staging_only') is True else app_home())
    if args.self_test:
        try:result=selftest(home,bundle,manifest,args.base,skip_online=args.skip_online,lan=args.self_test_lan)
        except Exception as exc:
            result={'status':'failed','error':str(exc)}
            if args.result:args.result.parent.mkdir(parents=True,exist_ok=True);args.result.write_text(json.dumps(result,indent=2)+'\n')
            else:print(json.dumps(result))
            return 1
        if args.result:args.result.parent.mkdir(parents=True,exist_ok=True);args.result.write_text(json.dumps(result,indent=2)+'\n')
        else:print(json.dumps(result,indent=2))
        return 0
    if sys.platform=='win32':
        try:C.windll.user32.SetProcessDpiAwarenessContext(C.c_void_p(-4))
        except (AttributeError,OSError):pass
    from .ui import Application
    Application(home,manifest,bundle).run()

if __name__=='__main__':sys.exit(main() or 0)
