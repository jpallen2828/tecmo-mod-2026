import ctypes
import json
import sys
import zipfile
import pytest
from pathlib import Path
from unittest.mock import patch
from app.phase11 import core

@pytest.mark.skipif(sys.platform != 'win32', reason='Windows file sharing semantics')
def test_upgrade_with_locked_old_emulator_preserves_controller_and_saves(tmp_path):
    home=tmp_path/'home';old=home/'runtime'/'mesen-2.2.1';old.mkdir(parents=True)
    old_exe=old/'Mesen.exe';old_exe.write_bytes(b'old executable')
    mapping={'A':4097,'B':4098,'Up':1,'Down':2,'Left':3,'Right':4,'Start':5,'Select':6}
    settings={'Nes':{'Port1':{'Mapping1':mapping}},'Preferences':{}}
    (old/'settings.json').write_text(json.dumps(settings))
    payload={'runtime/Mesen.exe':b'new executable','game/'+core.ROM_NAME:b'new rom'}
    bundle=tmp_path/'bundle.zip'
    with zipfile.ZipFile(bundle,'w') as z:
        for name,data in payload.items():z.writestr(name,data)
    manifest={'files':{name:core.digest(data) for name,data in payload.items()},'payload_sha256':core.digest(bundle.read_bytes()),'emulator_sha256':core.digest(payload['runtime/Mesen.exe']),'profile':'private'}
    kernel=ctypes.WinDLL('kernel32',use_last_error=True);kernel.CreateFileW.restype=ctypes.c_void_p
    handle=kernel.CreateFileW(str(old_exe),0x80000000,1,None,3,0,None)
    assert handle not in (None,ctypes.c_void_p(-1).value)
    try:
        with patch.object(core,'ROM_SHA',core.digest(payload['game/'+core.ROM_NAME])):
            exe,rom,runtime=core.prepare(home,bundle,manifest)
            assert exe.read_bytes()==b'new executable' and old_exe.read_bytes()==b'old executable'
            result=json.loads((runtime/'settings.json').read_text())
            assert result['Nes']['Port1']['Mapping1']==mapping
            assert result['Preferences']['SaveDataFolder']==str((old/'Saves').resolve())
            assert result['Preferences']['SaveStateFolder']==str((old/'SaveStates').resolve())
            assert core.runtime_settings_path(home,manifest)==runtime/'settings.json'
            assert core.prepare(home,bundle,manifest)[2]==runtime
    finally:kernel.CloseHandle(ctypes.c_void_p(handle))

def test_runtime_migration_keeps_user_overrides(tmp_path):
    old=tmp_path/'old';new=tmp_path/'new';old.mkdir();new.mkdir()
    (old/'settings.json').write_text(json.dumps({'Preferences':{'OverrideSaveDataFolder':True,'SaveDataFolder':'custom'}}))
    core.migrate_runtime_settings(old,new)
    prefs=json.loads((new/'settings.json').read_text())['Preferences']
    assert prefs['SaveDataFolder']=='custom'
    assert prefs['SaveStateFolder']==str((old/'SaveStates').resolve())

def test_controller_mappings_follow_switch_to_an_existing_runtime(tmp_path):
    current=tmp_path/'current';previous=tmp_path/'previous';current.mkdir();previous.mkdir()
    settings={'Nes':{'Port1':{'Mapping1':{'A':101,'B':102}},'Port2':{'Mapping1':{'A':201}},'Region':'NTSC'},'Preferences':{'SaveDataFolder':'current'}}
    stale={'Nes':{'Port1':{'Mapping1':{'A':1}},'Port2':{'Mapping1':{'A':2}},'Region':'PAL'},'Preferences':{'SaveDataFolder':'previous'}}
    source=current/'settings.json';target=previous/'settings.json';source.write_text(json.dumps(settings));target.write_text(json.dumps(stale))
    core.migrate_runtime_settings(current,previous)
    result=json.loads(target.read_text())
    assert result['Nes']['Port1']==settings['Nes']['Port1']
    assert result['Nes']['Port2']==settings['Nes']['Port2']
    assert result['Nes']['Region']=='PAL' and result['Preferences']==stale['Preferences']
    assert json.loads(source.read_text())==settings
    before=target.read_bytes();core.migrate_runtime_settings(current,previous);assert target.read_bytes()==before

def test_runtime_migration_does_not_replace_unreadable_settings(tmp_path):
    current=tmp_path/'current';previous=tmp_path/'previous';current.mkdir();previous.mkdir()
    (current/'settings.json').write_text(json.dumps({'Nes':{'Port1':{'Mapping1':{'A':101}}}}))
    target=previous/'settings.json';target.write_text('{bad')
    with pytest.raises(core.ResourceError):core.migrate_runtime_settings(current,previous)
    assert target.read_text()=='{bad'

def test_new_runtime_can_reuse_more_recent_staging_controller_mapping(tmp_path):
    home=tmp_path/'home';production=home/'runtime'/'mesen-2.2.1';stage=home/'local-netplay-staging';stage_runtime=stage/'runtime'/'mesen-2.2.1';target=home/'runtime'/'new'
    for p in (production,stage_runtime,target):p.mkdir(parents=True)
    older={'Nes':{'Port1':{'Mapping1':{'A':1}},'Region':'NTSC'},'Preferences':{'OverrideSaveDataFolder':True,'SaveDataFolder':'production'}}
    mapping=dict.fromkeys(('A','B','Up','Down','Left','Right','Start','Select'),42)
    newer={'Nes':{'Port1':{'Mapping1':mapping},'Region':'PAL'},'Preferences':{'SaveDataFolder':'staging'}}
    a=production/'settings.json';b=stage_runtime/'settings.json';a.write_text(json.dumps(older));b.write_text(json.dumps(newer))
    import os
    os.utime(a,ns=(1_000_000_000,1_000_000_000));os.utime(b,ns=(2_000_000_000,2_000_000_000))
    core.migrate_runtime_settings(production,target)
    core.migrate_recent_staging_controls(home,production,target)
    result=json.loads((target/'settings.json').read_text())
    assert result['Nes']['Port1']['Mapping1']==mapping
    assert result['Nes']['Region']=='NTSC' and result['Preferences']['SaveDataFolder']=='production'
    assert json.loads(a.read_text())==older and json.loads(b.read_text())==newer

@pytest.mark.skipif(sys.platform != 'win32', reason='Windows file sharing semantics')
def test_v3_upgrade_avoids_a_locked_core_in_the_old_runtime(tmp_path):
    from app.phase13.compatibility_v3 import runtime_identity
    home=tmp_path/'home';inventory={'Mesen.exe':core.digest(b'new emulator'),'MesenCore.dll':core.digest(b'correct core')}
    old=home/'runtime'/('mesen-2.2.1-'+runtime_identity(inventory));old.mkdir(parents=True)
    (old/'settings.json').write_text(json.dumps({'Nes':{'Port1':{'Mapping1':{'A':123}}},'Preferences':{}}))
    (home/'runtime'/'current-runtime.json').write_text(json.dumps({'name':old.name}))
    locked=old/'MesenCore.dll';locked.write_bytes(b'old controller core')
    payload={'runtime/Mesen.exe':b'new emulator','runtime/MesenCore.dll':b'correct core','game/'+core.ROM_NAME:b'game'}
    bundle=tmp_path/'payload.zip'
    with zipfile.ZipFile(bundle,'w') as z:
        for name,value in payload.items():z.writestr(name,value)
    manifest={'files':{name:core.digest(value) for name,value in payload.items()},'payload_sha256':core.digest(bundle.read_bytes()),'emulator_sha256':inventory['Mesen.exe'],'profile':'private','online_protocol':'tecmo-online-v3','runtime_platform':'windows-x64','runtime_inventory':inventory}
    kernel=ctypes.WinDLL('kernel32',use_last_error=True);kernel.CreateFileW.restype=ctypes.c_void_p
    handle=kernel.CreateFileW(str(locked),0x80000000,1,None,3,0,None)
    assert handle not in (None,ctypes.c_void_p(-1).value)
    try:
        with patch.object(core,'ROM_SHA',core.digest(b'game')):
            _,_,runtime=core.prepare(home,bundle,manifest)
        assert runtime!=old and (runtime/'MesenCore.dll').read_bytes()==b'correct core'
        assert locked.read_bytes()==b'old controller core'
        assert json.loads((runtime/'settings.json').read_text())['Nes']['Port1']['Mapping1']['A']==123
    finally:kernel.CloseHandle(ctypes.c_void_p(handle))
