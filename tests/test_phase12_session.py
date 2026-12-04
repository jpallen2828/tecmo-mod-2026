import json,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from app.phase12 import session,playbooks
from app.phase11 import core
@unittest.skipUnless((ROOT/'Tecmo Bowl (USA).nes').exists(),'Local private assets required')
class SessionTests(unittest.TestCase):
 def test_determinism_and_isolation(self):
  with tempfile.TemporaryDirectory(prefix='Tecmo Ω ') as td:
   h=Path(td);r=h/'runtime';a=r/'phase12';a.mkdir(parents=True)
   (a/'playbooks.bin').write_bytes(playbooks.extract_library((ROOT/'Tecmo Bowl (USA).nes').read_bytes()))
   (a/'rb2-metadata.json').write_bytes((ROOT/'data/rosters/phase12/rb2-metadata.json').read_bytes());(a/'approved-264.json').write_bytes((ROOT/'data/ratings/phase9/approved-264.json').read_bytes())
   baseline=ROOT/'builds/branding-uniforms'/core.ROM_NAME
   x=session.prepare_session(h,baseline,r,'DEN',3,'JAX',5,'local','a'*64);y=session.prepare_session(h,baseline,r,'DEN',3,'JAX',5,'local','a'*64)
   self.assertEqual(x[2],y[2]);self.assertEqual(x[0],y[0]);self.assertEqual(x[0].name,core.ROM_NAME)
   z=session.prepare_session(h,baseline,r,'DEN',5,'JAX',1,'cpu','a'*64)
   self.assertNotEqual(x[0],z[0]);self.assertNotEqual(x[2]['prepared_rom_sha256'],z[2]['prepared_rom_sha256']);self.assertEqual(z[2]['cpu_participant'],2)
   self.assertEqual(x[2]['participants'][1]['controller'],2);self.assertEqual(z[2]['participants'][1]['controller'],None)
   with self.assertRaises(ValueError):session.prepare_session(h,baseline,r,'DEN',5,'DEN',3,'cpu','a'*64)
   with self.assertRaises(ValueError):session.prepare_session(h,baseline,r,'DEN',5,'JAX',3,'cpu','a'*64)
   with self.assertRaises(ValueError):session.prepare_session(h,baseline,r,'DEN',5,'JAX',1,'cpu','z'*64)
   exe=r/'Mesen.exe';exe.write_bytes(b'verified emulator fixture');identity=core.digest(exe.read_bytes())
   online=session.prepare_session(h,baseline,r,'DEN',3,'JAX',5,'online','a'*64,identity)
   self.assertEqual(online[2]['participants'][1]['controller'],2);self.assertEqual(online[2]['cpu_participant'],None)
   self.assertEqual(online[2]['online_identity']['emulator_sha256'],identity)
   self.assertEqual(online[2]['online_identity']['protocol_version'],'tecmo-online-v2')
   with self.assertRaises(ValueError):session.prepare_session(h,baseline,r,'DEN',3,'JAX',5,'online','a'*64,'0'*64)
   (a/'approved-264.json').write_bytes(b'bad')
   with self.assertRaises(ValueError):session.prepare_session(h,baseline,r,'DEN',5,'JAX',1,'cpu','a'*64)
class StateIsolationTests(unittest.TestCase):
 def test_state_paths_are_isolated_and_restored(self):
  from unittest.mock import Mock
  with tempfile.TemporaryDirectory(prefix='Tecmo states ') as td:
   p=Path(td);exe=p/'Mesen.exe';rom=p/'game.nes';script=p/'session/startup.lua';script.parent.mkdir();exe.touch();rom.touch();script.touch()
   original={'Preferences':{'OverrideSaveStateFolder':True,'SaveStateFolder':'existing path','Other':42}}
   (p/'settings.json').write_text(json.dumps(original));child=Mock();child.poll.return_value=None
   factory=Mock(return_value=child);game=core.GameSession(factory);game.start(exe,rom,p,core.DEFAULTS,script=script)
   args=factory.call_args.args[0];self.assertIn(str(script),args);self.assertIn('--debug.scriptwindow.autostartscriptonload=true',args);self.assertIn('--nes.port2.type=NesController',args)
   cfg=json.loads((p/'settings.json').read_text());self.assertEqual(cfg['Preferences']['SaveStateFolder'],str(script.parent/'states'));self.assertEqual(cfg['Preferences']['Other'],42)
   child.poll.return_value=0;self.assertEqual(game.poll(),0);cfg=json.loads((p/'settings.json').read_text());self.assertEqual(cfg['Preferences']['SaveStateFolder'],'existing path');self.assertTrue(cfg['Preferences']['OverrideSaveStateFolder'])
   self.assertFalse((p/'phase12-state-preferences.json').exists())
if __name__=='__main__':unittest.main()
