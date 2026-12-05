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
