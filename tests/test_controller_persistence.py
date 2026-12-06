"""Check controller settings survive independent launcher processes."""
import json
from pathlib import Path
import subprocess
import sys

from app.phase11.core import DEFAULTS, command


def test_saved_mapping_and_onboarding_survive_launcher_restarts(tmp_path):
    home = tmp_path / 'profile'
    runtime = home / 'runtime' / ('mesen-2.2.1-' + 'a'*64)
    runtime.mkdir(parents=True)
    (home / 'runtime' / 'current-runtime.json').write_text(json.dumps({'name': runtime.name}))
    (home / 'first-run.json').write_text('{"controller_setup":"saved"}')
    p1 = {'Type':'NesController', 'Mapping1':{'A':21,'B':22,'Up':23,'Down':24,'Left':25,'Right':26,'Start':27,'Select':28}}
    p2 = {'Type':'NesController', 'Mapping1':{'A':31,'B':32,'Up':33,'Down':34,'Left':35,'Right':36,'Start':37,'Select':38}}
    (runtime / 'settings.json').write_text(json.dumps({'Nes':{'Port1':p1,'Port2':p2},'Preferences':{}}))
    script = '''
import json,sys
from pathlib import Path
from app.phase11.core import DEFAULTS,needs_controller_onboarding,previous_runtime,translate_settings
home=Path(sys.argv[1]); runtime=previous_runtime(home)
prompt=needs_controller_onboarding(home,home/'settings.json')
config=json.loads(translate_settings(runtime,DEFAULTS).read_text())
print(json.dumps({'prompt':prompt,'port1':config['Nes']['Port1'],'port2':config['Nes']['Port2']}))
'''
    for _ in range(2):
        result = subprocess.run([sys.executable, '-c', script, str(home)], check=True,
                                capture_output=True, text=True)
        assert json.loads(result.stdout) == {'prompt':False, 'port1':p1, 'port2':p2}


def test_online_session_does_not_write_temporary_emulator_settings(tmp_path):
    config = tmp_path / 'online.tnp'; config.touch()
    flags = command(Path('Mesen'), Path('game.nes'), DEFAULTS, online_config=config)
    assert '--donotsavesettings' in flags
