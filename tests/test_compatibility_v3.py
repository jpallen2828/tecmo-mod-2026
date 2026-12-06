import pytest
from app.phase13.compatibility_v3 import compatible_v3, compatible_configurations_v3, runtime_identity, verify_runtime
import hashlib
from app.phase13.protocol import IDENTITIES, HASH_FIELDS

def make_identity(platform,exe,runtime):
 d={k:('a'*64 if k in HASH_FIELDS else 'same') for k in IDENTITIES}
 d.update(protocol_version='tecmo-online-v3',platform=platform,emulator_sha256=exe,runtime_sha256=runtime)
 return d

def test_runtime_inventory_is_order_independent_and_rejects_unsafe_paths():
 assert runtime_identity({'a':'1'*64,'b':'2'*64})==runtime_identity({'b':'2'*64,'a':'1'*64})
 with pytest.raises(ValueError):runtime_identity({'../bad':'1'*64})

def test_cross_platform_requires_approved_exact_runtime_and_matching_game_data():
 a=make_identity('windows-x64','1'*64,'2'*64);b=make_identity('macos-x64','3'*64,'4'*64)
 approved={'windows-x64':{('1'*64,'2'*64)},'macos-x64':{('3'*64,'4'*64)}}
 assert not compatible_v3(a,b,approved)
 approved['__combinations__']={frozenset((('windows-x64','1'*64,'2'*64),('macos-x64','3'*64,'4'*64)))}
 assert compatible_v3(a,b,approved)
 b['branding_sha256']='5'*64
 assert not compatible_v3(a,b,approved)
 b['runtime_sha256']='6'*64
 with pytest.raises(ValueError):compatible_v3(a,b,approved)

def test_verify_runtime_detects_file_changes_and_symlinks(tmp_path):
 p=tmp_path/'Mesen';p.write_bytes(b'original')
 inventory={'Mesen':hashlib.sha256(b'original').hexdigest()};expected=runtime_identity(inventory)
 assert verify_runtime(tmp_path,inventory,expected)==expected
 p.write_bytes(b'tampered')
 with pytest.raises(ValueError):verify_runtime(tmp_path,inventory,expected)
 p.unlink();p.symlink_to(tmp_path/'other')
 with pytest.raises(ValueError):verify_runtime(tmp_path,inventory,expected)

def test_prepared_configurations_retain_all_shared_checks():
 a=make_identity('windows-x64','1'*64,'2'*64);b=make_identity('macos-x64','3'*64,'4'*64)
 approved={'windows-x64':{('1'*64,'2'*64)},'macos-x64':{('3'*64,'4'*64)}}
 approved['__combinations__']={frozenset((('windows-x64','1'*64,'2'*64),('macos-x64','3'*64,'4'*64)))}
 x={'online_identity':a,'emulator_sha256':a['emulator_sha256'],'prepared_rom_sha256':'7'*64}
 y={'online_identity':b,'emulator_sha256':b['emulator_sha256'],'prepared_rom_sha256':'7'*64}
 assert compatible_configurations_v3(x,y,approved)
 y['prepared_rom_sha256']='8'*64
 assert not compatible_configurations_v3(x,y,approved)
 y['prepared_rom_sha256']='7'*64;y['emulator_sha256']='1'*64
 assert not compatible_configurations_v3(x,y,approved)

def test_service_allowlist_is_explicit_and_strict(tmp_path):
 import json
 from services.phase13.server import read_v3_allowlist
 p=tmp_path/'allowlist.json';p.write_text(json.dumps({'macos-x64':[['1'*64,'2'*64]]}))
 assert read_v3_allowlist(p)=={'macos-x64':{('1'*64,'2'*64)}}
 p.write_text(json.dumps({'runtimes':{'macos-x64':[['1'*64,'2'*64]],'windows-x64':[['3'*64,'4'*64]]},'combinations':[[['macos-x64','1'*64,'2'*64],['windows-x64','3'*64,'4'*64]]]}))
 assert len(read_v3_allowlist(p)['__combinations__'])==1
 p.write_text(json.dumps({'runtimes':{'macos-x64':[['1'*64,'2'*64]]},'combinations':[[['macos-x64','1'*64,'2'*64],['windows-x64','3'*64,'4'*64]]]}))
 with pytest.raises(ValueError):read_v3_allowlist(p)
 p.write_text(json.dumps({'macos-x64':[['1'*64,'not-a-hash']]}))
 with pytest.raises(ValueError):read_v3_allowlist(p)

def test_service_v3_policy_is_opt_in_and_shared_with_client():
 from services.phase13.server import resolve_v3_policy
 from app.phase13.compatibility_v3 import APPROVED_RUNTIMES
 assert resolve_v3_policy() is None
 assert resolve_v3_policy(use_builtins=True) is APPROVED_RUNTIMES
 with pytest.raises(ValueError):resolve_v3_policy('unread.json',True)
