"""Headless tests of parent-app preparation, configuration and lifecycle."""
import json
import io
from pathlib import Path
import tempfile
import unittest
import zipfile
from unittest.mock import Mock,patch
from app.phase11 import core

ROOT=Path(__file__).resolve().parents[1]

class SettingsTests(unittest.TestCase):
    def test_round_trip_and_invalid_recovery(self):
        with tempfile.TemporaryDirectory(prefix='Tecmo test Ω ') as t:
            store=core.SettingsStore(Path(t));s=store.load();s.update(volume=34,fullscreen=True)
            store.save(s);self.assertEqual(store.load(),s)
            store.path.write_text('{ broken')
            self.assertEqual(store.load(),core.DEFAULTS);self.assertTrue(store.warning)
            self.assertEqual(store.path.read_text(),'{ broken')
    def test_reject_invalid_settings(self):
        for values in ({'volume':101},{'volume':True},{'mute':'yes'},{'aspect':'invalid'}):
            with self.subTest(values=values),self.assertRaises(ValueError):core.normalize_settings(values)
    def test_native_config_preserves_controller_bindings(self):
        with tempfile.TemporaryDirectory(prefix='Tecmo config ') as t:
            p=Path(t);seed={'Nes':{'Port2':{'Type':'NesController','Mapping1':{'A':123}}},'Other':{'value':1}}
            (p/'settings.json').write_text(json.dumps(seed));s=core.DEFAULTS.copy();s.update(mute=True,volume=23,enhanced_graphics=False)
            cfg=json.loads(core.translate_settings(p,s).read_text())
            self.assertEqual(cfg['Nes']['Port2'],seed['Nes']['Port2']);self.assertFalse(cfg['Nes']['EnableHdPacks'])
            self.assertFalse(cfg['Audio']['EnableAudio']);self.assertEqual(cfg['Audio']['MasterVolume'],23);self.assertEqual(cfg['Other'],seed['Other'])
    def test_corrupt_native_config_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/'settings.json').write_text('bad')
            with self.assertRaises(core.ResourceError):core.translate_settings(p,core.DEFAULTS)
            self.assertEqual((p/'settings.json').read_text(),'bad')
            core.restore_emulator_settings(p,core.DEFAULTS)
            backup=list(p.glob('settings.invalid-*.json'))
            self.assertEqual(len(backup),1);self.assertEqual(backup[0].read_text(),'bad')
            self.assertEqual(json.loads((p/'settings.json').read_text())['Nes']['Port2']['Type'],'NesController')

class SessionTests(unittest.TestCase):
    def test_process_command_and_duplicate_guard(self):
        with tempfile.TemporaryDirectory(prefix='Tecmo path with spaces ') as t:
            p=Path(t);exe=p/'Mesen.exe';rom=p/'game.nes';exe.touch();rom.touch();proc=Mock();proc.poll.return_value=None;factory=Mock(return_value=proc)
            s=core.GameSession(factory);settings={**core.DEFAULTS,'fullscreen':True}
            s.start(exe,rom,p,settings);args,kw=factory.call_args
            self.assertEqual(args[0],[str(exe),str(rom),'--fullscreen']);self.assertEqual(kw['cwd'],str(p))
            with self.assertRaises(core.ResourceError):s.start(exe,rom,p,settings)
            proc.poll.return_value=0;s.start(exe,rom,p,settings,configure=True);self.assertNotIn('--fullscreen',factory.call_args.args[0])
    def test_game_fullscreen_is_independent_of_saved_launcher_choice(self):
        settings={**core.DEFAULTS,'fullscreen':False}
        args=core.command(Path('Mesen.exe'),Path('game.nes'),settings)
        self.assertIn('--fullscreen',args)
        self.assertNotIn('--fullscreen',core.command(Path('Mesen.exe'),Path('game.nes'),settings,configure=True))
    def test_stopping_real_child_releases_lock_for_next_session(self):
        import subprocess,sys
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);script=p/'sleep.py';script.write_text('import time; time.sleep(60)')
            def launch(args,**kwargs):return subprocess.Popen(args,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),**kwargs)
            first=core.GameSession(launch,p/'session.lock');second=core.GameSession(launch,p/'session.lock')
            first.start(Path(sys.executable),script,p,core.DEFAULTS)
            try:
                with self.assertRaises(core.ResourceError):second.start(Path(sys.executable),script,p,core.DEFAULTS)
                first.stop();self.assertIsNotNone(first.process.poll())
                second.start(Path(sys.executable),script,p,core.DEFAULTS)
            finally:
                first.stop();second.stop()
    def test_missing_emulator_reports_error(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)
            with self.assertRaises(core.ResourceError):core.GameSession().start(p/'no.exe',p/'no.nes',p,core.DEFAULTS)
    def test_cross_session_lock_and_release(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);exe=p/'Mesen.exe';rom=p/'game.nes';exe.touch();rom.touch()
            child=Mock();child.poll.return_value=None
            first=core.GameSession(Mock(return_value=child),p/'session.lock')
            second=core.GameSession(Mock(return_value=Mock()),p/'session.lock')
            first.start(exe,rom,p,core.DEFAULTS)
            with self.assertRaises(core.ResourceError):second.start(exe,rom,p,core.DEFAULTS)
            child.poll.return_value=0;self.assertEqual(first.poll(),0)
            second.start(exe,rom,p,core.DEFAULTS);second.process.poll.return_value=0;second.poll()
    def test_resource_path_validation(self):
        for name in ('../bad','/bad','x/../../y','C:/bad','x\\y'):
            with self.subTest(name=name),self.assertRaises(core.ResourceError):core.safe_member(name)
    def test_corrupted_bundle_is_rejected_before_extraction(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);bundle=p/'payload.zip';bundle.write_bytes(b'corrupt')
            with self.assertRaises(core.ResourceError):core.prepare(p/'user',bundle,{'payload_sha256':'0'*64,'files':{}})
            self.assertFalse((p/'user').exists())
    def test_macos_manifest_executable_is_verified_and_made_executable(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);bundle=p/'payload.zip';binary=b'mac emulator';rom=b'game'
            payload={'runtime/Mesen.app/Contents/MacOS/Mesen':binary,'game/'+core.ROM_NAME:rom}
            with zipfile.ZipFile(bundle,'w') as z:
                for name,data in payload.items():z.writestr(name,data)
            manifest={'files':{name:core.digest(data) for name,data in payload.items()},
                      'payload_sha256':core.digest(bundle.read_bytes()),'emulator_sha256':core.digest(binary),
                      'runtime_executable':'Mesen.app/Contents/MacOS/Mesen','profile':'private'}
            with patch.object(core,'ROM_SHA',core.digest(rom)),patch.object(core.sys,'platform','darwin'):
                exe,_,_=core.prepare(p/'home',bundle,manifest)
                self.assertEqual(exe.read_bytes(),binary)
                if core.os.name!='nt':self.assertTrue(exe.stat().st_mode & 0o111)
                exe.chmod(0o600)
                again=core.prepare(p/'home',bundle,manifest)[0]
                if core.os.name!='nt':self.assertTrue(again.stat().st_mode & 0o111)
                manifest['runtime_executable']='../escape'
                with self.assertRaises(core.ResourceError):core.prepare(p/'home',bundle,manifest)
    @unittest.skipUnless((ROOT/'Mesen_2.2.1_Windows.zip').exists(),'Official emulator archive is local only')
    def test_public_emulator_bootstrap_checks_official_archive(self):
        archive=(ROOT/'Mesen_2.2.1_Windows.zip').read_bytes()
        with tempfile.TemporaryDirectory() as t:
            result=core.fetch_emulator(Path(t),lambda url,timeout:io.BytesIO(archive))
            self.assertEqual(core.digest(result.read_bytes()),core.EMULATOR_SHA)
            with self.assertRaises(core.ResourceError):core.fetch_emulator(Path(t),lambda url,timeout:io.BytesIO(b'not an archive'))

class MenuTests(unittest.TestCase):
    def test_keyboard_selection_wraps_and_activates(self):
        from app.phase11.ui import Application
        class Stub:
            modal=False;selected=0
            menu_buttons=[Mock(),Mock(),Mock()]
            highlight=Mock();play_menu_sound=Mock()
        s=Stub();Application.move(s,-1);self.assertEqual(s.selected,2)
        Application.activate(s);s.menu_buttons[2].invoke.assert_called_once()
        s.modal=True;Application.move(s,1);self.assertEqual(s.selected,2)

@unittest.skipUnless((ROOT/'Tecmo Bowl (USA).nes').exists(),'Verified base ROM is local only')
class PatchTests(unittest.TestCase):
    def test_checked_rebuild_and_rejection(self):
        manifest=json.loads((ROOT/'builds/branding-uniforms/manifest.json').read_text())
        patch={'base_sha256':core.BASE_SHA,'result_sha256':core.ROM_SHA,'edits':[
            {'offset':v['start'],'expected_hex':v['before_hex'],'replacement_hex':v['after_hex']} for v in manifest['rom_changes']]}
        with tempfile.TemporaryDirectory(prefix='Tecmo patch Ω ') as t:
            dest=Path(t)/'builds'/'game.nes';core.prepare_from_base(ROOT/'Tecmo Bowl (USA).nes',patch,dest)
            self.assertEqual(core.digest(dest.read_bytes()),core.ROM_SHA)
            bad=dict(patch);bad['edits']=patch['edits']+[patch['edits'][0]]
            with self.assertRaises(core.ResourceError):core.prepare_from_base(ROOT/'Tecmo Bowl (USA).nes',bad,Path(t)/'builds'/'bad.nes')
            with self.assertRaises(core.ResourceError):core.verify_base(dest)
    def test_public_import_workflow_with_simulated_verified_emulator(self):
        manifest=json.loads((ROOT/'builds/branding-uniforms/manifest.json').read_text())
        plan={'base_sha256':core.BASE_SHA,'result_sha256':core.ROM_SHA,'edits':[
            {'offset':v['start'],'expected_hex':v['before_hex'],'replacement_hex':v['after_hex']} for v in manifest['rom_changes']]}
        with tempfile.TemporaryDirectory(prefix='Tecmo import Ω ') as t:
            p=Path(t);bundle=p/'public.zip';raw=json.dumps(plan).encode();files={'game/patch.json':core.digest(raw)}
            with zipfile.ZipFile(bundle,'w') as z:z.writestr('game/patch.json',raw)
            metadata={'files':files,'profile':'public','payload_sha256':core.digest(bundle.read_bytes())}
            def fake_download(runtime):
                target=runtime/'Mesen.exe';core.atomic_write(target,(ROOT/'tools/mesen/Mesen.exe').read_bytes());return target
            with patch.object(core,'fetch_emulator',fake_download):
                with self.assertRaises(core.MissingBaseROM):core.prepare(p/'user',bundle,metadata)
                exe,rom,runtime=core.prepare(p/'user',bundle,metadata,ROOT/'Tecmo Bowl (USA).nes')
            self.assertEqual(core.digest(rom.read_bytes()),core.ROM_SHA)
            self.assertEqual(core.digest(exe.read_bytes()),core.EMULATOR_SHA)
            with zipfile.ZipFile(bundle) as z:self.assertFalse(any(n.endswith(('.nes','.exe')) for n in z.namelist()))

if __name__=='__main__':unittest.main()

class WindowCloseTests(unittest.TestCase):
    def test_close_cancels_online_and_stops_session_even_if_busy(self):
        from app.phase11.ui import Application
        app=Mock();app.closing=False;app.busy=True;app.online_controller=Mock();app.session=Mock();app.root=Mock()
        Application.close(app)
        self.assertTrue(app.closing);app.online_controller.shutdown.assert_called_once();app.session.stop.assert_called_once();app.root.destroy.assert_called_once()
    def test_close_destroys_window_if_online_shutdown_fails(self):
        from app.phase11.ui import Application
        app=Mock();app.closing=False;app.online_controller.shutdown.side_effect=OSError('example')
        with self.assertRaises(OSError):Application.close(app)
        app.session.stop.assert_called_once();app.root.destroy.assert_called_once()
