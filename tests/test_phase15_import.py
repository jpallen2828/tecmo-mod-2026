from pathlib import Path
import pytest
from app.phase11 import core
from app.phase12.playbooks import LIBRARY_SHA

ROOT=Path(__file__).resolve().parents[1]

def test_locally_derive_and_reuse_original_playbooks(tmp_path):
 original=ROOT/'Tecmo Bowl (USA).nes'
 if not original.exists():pytest.skip('Original user ROM is local only')
 before=core.digest(original.read_bytes())
 with pytest.raises(core.MissingBaseROM):core.prepare_original_playbooks(tmp_path,None)
 bad=tmp_path/'wrong.nes';bad.write_bytes(b'not an NES game')
 with pytest.raises(core.ResourceError):core.prepare_original_playbooks(tmp_path,bad)
 result=core.prepare_original_playbooks(tmp_path,original)
 assert core.digest(result.read_bytes())==LIBRARY_SHA
 assert core.prepare_original_playbooks(tmp_path,None)==result
 assert core.digest(original.read_bytes())==before

def test_import_needed_if_game_or_playbooks_missing(tmp_path):
 manifest={'files':{'game/patch.json':'placeholder'},'derive_playbooks':True}
 assert core.requires_original_import(tmp_path,manifest)
 assert not core.requires_original_import(tmp_path,{'files':{}})

def test_complete_local_import_and_reuse_without_bundled_rom(tmp_path):
 import json,zipfile
 original=ROOT/'Tecmo Bowl (USA).nes';evidence=ROOT/'builds/branding-uniforms/manifest.json'
 if not original.exists() or not evidence.exists():pytest.skip('Local source material unavailable')
 plan=json.loads(evidence.read_text())
 patch={'base_sha256':core.BASE_SHA,'result_sha256':core.ROM_SHA,'edits':[{'offset':e['start'],'expected_hex':e['before_hex'],'replacement_hex':e['after_hex']} for e in plan['rom_changes']]}
 payload={'game/patch.json':json.dumps(patch).encode(),'runtime/Mesen.exe':b'custom emulator fixture'}
 bundle=tmp_path/'public-test.zip'
 with zipfile.ZipFile(bundle,'w') as z:
  for name,data in payload.items():z.writestr(name,data)
 manifest={'profile':'public','derive_playbooks':True,'payload_sha256':core.digest(bundle.read_bytes()),'emulator_sha256':core.digest(payload['runtime/Mesen.exe']),'files':{k:core.digest(v) for k,v in payload.items()}}
 home=tmp_path/'profile';assert core.requires_original_import(home,manifest)
 with pytest.raises(core.MissingBaseROM):core.prepare(home,bundle,manifest)
 exe,rom,runtime=core.prepare(home,bundle,manifest,original)
 assert core.digest(rom.read_bytes())==core.ROM_SHA
 assert core.digest((runtime/'phase12/playbooks.bin').read_bytes())==LIBRARY_SHA
 assert not core.requires_original_import(home,manifest)
 assert core.prepare(home,bundle,manifest)[1].read_bytes()==rom.read_bytes()
 assert core.digest(original.read_bytes())==core.BASE_SHA

def test_public_first_launch_starts_import_before_controller_setup(tmp_path):
 from unittest.mock import Mock,patch
 from app.phase11.ui import Application
 app=Mock();app.home=tmp_path;app.manifest={'profile':'public','files':{'game/patch.json':'fixture'}}
 with patch('app.phase11.ui.requires_original_import',return_value=True):Application.finish_splash(app)
 app.begin_original_import.assert_called_once();app.finish_onboarding.assert_not_called()
 with patch('app.phase11.ui.requires_original_import',return_value=False):Application.finish_splash(app)
 app.finish_onboarding.assert_called_once()

def test_existing_public_game_rejects_wrong_rom_without_mutating_it(tmp_path):
 wrong=tmp_path/'wrong.nes';wrong.write_bytes(b'not the original game');before=wrong.read_bytes()
 with pytest.raises(core.ResourceError):core.prepare_original_playbooks(tmp_path/'runtime',wrong)
 assert wrong.read_bytes()==before
 assert not (tmp_path/'runtime/phase12/playbooks.bin').exists()
