from pathlib import Path
from unittest.mock import patch
from app.phase11 import core

def test_macos_app_data_directory_ignores_windows_environment(monkeypatch):
 monkeypatch.setenv('LOCALAPPDATA','C:/not-a-mac-home')
 with patch.object(core.sys,'platform','darwin'),patch.object(Path,'home',return_value=Path('/Users/example')):
  assert core.app_home()==Path('/Users/example/Library/Application Support/Tecmo Mod 2026')

def test_windows_app_data_path_remains_unchanged(monkeypatch):
 monkeypatch.setenv('LOCALAPPDATA','C:/Users/example/AppData/Local')
 with patch.object(core.sys,'platform','win32'):
  assert core.app_home()==Path('C:/Users/example/AppData/Local/Tecmo Mod 2026')

def test_posix_lock_uses_nonblocking_exclusive_and_unlock():
 import sys
 from types import SimpleNamespace
 from unittest.mock import Mock,patch
 fake=SimpleNamespace(LOCK_EX=2,LOCK_NB=4,LOCK_UN=8,flock=Mock());file=Mock();file.fileno.return_value=9
 with patch.dict(sys.modules,{'fcntl':fake}):
  core.lock_session_file(file,platform='posix');core.unlock_session_file(file,platform='posix')
 assert fake.flock.call_args_list[0].args==(9,6)
 assert fake.flock.call_args_list[1].args==(9,8)

def test_macos_gamecontroller_bindings_use_mesen_port_and_button_indices():
 from app.phase14.input import macos_bindings_mask
 bindings=[('A',0x1000),('Up',0x1008),('B',0x1101),('Start',0x1106),('Down',0x0fff)]
 assert macos_bindings_mask(bindings,[{0,8},{1,6}])==0x3011
 assert macos_bindings_mask(bindings,[set()])==0
