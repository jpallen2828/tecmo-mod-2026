"""Checked session files for the Phase 12 launcher integration."""
from __future__ import annotations
import json
from .playbooks import prepare_match,LIBRARY_SHA,MASTER_SHA,METADATA_SHA,TEAMS,sha
from .startup import local_startup
from .defaults import DEFAULTS
from app.phase11.core import ROM_NAME,ROM_SHA,BASE_SHA,EMULATOR_SHA,atomic_write,MatchConfiguration

def prepare_session(home,baseline,runtime,team1,book1,team2,book2,mode,graphics_manifest_sha,online_emulator_sha=None,online_emulation_speed=100,online_v3=None,online_macos_v2=None):
 if mode not in ('local','cpu','online'):raise ValueError('Unsupported match mode')
 if team1 not in TEAMS or team2 not in TEAMS or team1==team2:raise ValueError('Two distinct valid teams are required')
 if mode=='cpu' and book2!=DEFAULTS[team2]:raise ValueError('CPU must use its recommended playbook')
 if not isinstance(graphics_manifest_sha,str) or len(graphics_manifest_sha)!=64 or any(c not in '0123456789abcdef' for c in graphics_manifest_sha):raise ValueError('Missing graphics identity')
 if mode=='online':
  if online_macos_v2 is not None:
   if online_v3 is not None or not isinstance(online_macos_v2,dict) or set(online_macos_v2)!={'executable','inventory'}:raise ValueError('Invalid macOS runtime information')
   from app.phase13.macos_v2 import verify_macos_runtime
   mac_compatibility=verify_macos_runtime(runtime,online_macos_v2['executable'],online_macos_v2['inventory'],online_emulator_sha)
  elif online_v3 is None:
   if not isinstance(online_emulator_sha,str) or len(online_emulator_sha)!=64 or not (runtime/'Mesen.exe').is_file() or sha((runtime/'Mesen.exe').read_bytes())!=online_emulator_sha:raise ValueError('Online emulator identity is not verified')
  else:
   from app.phase13.compatibility_v3 import runtime_identity,verify_runtime
   if not isinstance(online_v3,dict) or set(online_v3)!={'platform','executable','inventory','approved'}:raise ValueError('Invalid v3 runtime information')
   inventory=online_v3['inventory'];exe=online_v3['executable']
   if not isinstance(inventory,dict) or not isinstance(exe,str) or inventory.get(exe)!=online_emulator_sha:raise ValueError('Online emulator identity is not verified')
   runtime_hash=runtime_identity(inventory);verify_runtime(runtime,inventory,runtime_hash)
 assets=runtime/'phase12';library=(assets/'playbooks.bin').read_bytes();metadata_raw=(assets/'rb2-metadata.json').read_bytes();master_raw=(assets/'approved-264.json').read_bytes()
 if sha(metadata_raw)!=METADATA_SHA or sha(master_raw)!=MASTER_SHA:raise ValueError('Approved roster data failed identity verification')
 metadata=json.loads(metadata_raw)['entries'];master=json.loads(master_raw)
 image,edits=prepare_match(baseline.read_bytes(),library,LIBRARY_SHA,[(team1,book1),(team2,book2)],metadata,master)
 config=MatchConfiguration(game_mode=mode,player1_team=team1,player2_team=team2,player1_playbook=book1,player2_playbook=book2,
                           cpu_participant=2 if mode=='cpu' else None,prepared_rom_sha256=sha(image),emulator_sha256=online_emulator_sha if mode=='online' else EMULATOR_SHA,
                           playbook_library_sha256=LIBRARY_SHA,graphics_manifest_sha256=graphics_manifest_sha).canonical()
 if mode=='online':
  if online_emulation_speed not in (100,300,600):raise ValueError('Unsupported online emulation speed')
  config['gameplay_settings']['emulation_speed']=online_emulation_speed
  config['gameplay_settings']['run_ahead_frames']=0
  config['gameplay_settings']['cheats']=False
  from app.phase13.identity import online_identity
  config['online_identity']=online_identity(graphics_manifest_sha,local_startup(team1,team2).encode('utf8'),online_emulator_sha)
  if online_macos_v2 is not None:config['online_identity']['application_compatibility']=mac_compatibility
  if online_v3 is not None:
   from app.phase13.compatibility_v3 import PROTOCOL_V3,validate_v3
   config['online_identity'].update(protocol_version=PROTOCOL_V3,platform=online_v3['platform'],runtime_sha256=runtime_hash)
   validate_v3(config['online_identity'],online_v3['approved'])
 raw=(json.dumps(config,sort_keys=True,separators=(',',':'))+'\n').encode();key=sha(raw)
 directory=home/'builds'/'sessions'/key;directory.mkdir(parents=True,exist_ok=True)
 rom=directory/ROM_NAME;script=directory/'startup.lua';manifest=directory/'match.json';audit=directory/'edits.json'
 audit_raw=(json.dumps({'schema':'tecmo-session-edits-v1','base_sha256':BASE_SHA,'baseline_sha256':ROM_SHA,'result_sha256':sha(image),'revision':'NES 2.0 PRG0','edits':edits},sort_keys=True,separators=(',',':'))+'\n').encode()
 for path,data in ((rom,image),(script,local_startup(team1,team2,cpu=mode=='cpu').encode()),(manifest,raw),(audit,audit_raw)):
  if path.exists() and path.read_bytes()!=data:raise ValueError('Conflicting session file')
  if not path.exists():atomic_write(path,data)
 return rom,script,config,edits
