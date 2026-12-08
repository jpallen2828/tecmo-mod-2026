import unittest,json,tempfile,hashlib
from pathlib import Path
from PIL import Image,ImageChops
from app.phase14.model import Selection,TEAM_ORDER,TEAM_NAMES,active_personnel,book_description,presentation_scale
from app.phase12.playbooks import BOOKS,TEAMS
from app.phase11.core import SettingsStore,DEFAULTS,command
ROOT=Path(__file__).resolve().parents[1]
class PresentationTests(unittest.TestCase):
 def test_team_identifiers_and_duplicate_guard(self):
  self.assertEqual(set(TEAM_ORDER),set(TEAMS));self.assertEqual(len(TEAM_NAMES),12)
  x=Selection();x.book(1,5);x.book(2,5);self.assertEqual((x.resolved(1),x.resolved(2)),(5,5))
  with self.assertRaises(ValueError):x.team(1,'JAX')
  self.assertEqual(x.team1,'DEN');x.team(1,'BUF');self.assertIsNone(x.book1)
 def test_personnel_from_approved_roster(self):
  rows=json.loads((ROOT/'data/ratings/phase9/approved-264.json').read_text(encoding='utf8'))['entries']
  for team in TEAM_ORDER:
   lookup={x['role']:x['player'] for x in rows if x['team']==team}
   dual=active_personnel(rows,team,5);standard=active_personnel(rows,team,0)
   for role in ('QB','RB1','RB2','WR1'):self.assertIn(lookup[role],dual)
   self.assertNotIn(lookup['WR2'],dual.split('DEFENSE')[0]);self.assertIn(lookup['WR2'],standard.split('DEFENSE')[0])
 @unittest.skipUnless((ROOT/'builds/phase12/research/all-plays/port1-book0-select.png').exists(),'Local capture fixtures not distributed')
 def test_authentic_captures_all_48(self):
  for book in range(12):
   source=Image.open(ROOT/f'builds/phase12/research/all-plays/port1-book{book}-select.png').convert('RGB')
   for slot,box in enumerate(((29,45,114,99),(125,45,210,99),(29,125,114,179),(125,125,210,179))):
    expected=source.crop(box).resize((340,216),Image.Resampling.NEAREST)
    actual=Image.open(ROOT/f'assets/phase14/plays/{book:02}-{slot}.png').convert('RGB')
    self.assertIsNone(ImageChops.difference(expected,actual).getbbox(),(book,slot))
 @unittest.skipUnless((ROOT/'assets/branding/helmets/extracted/DEN.png').exists(),'Local source artwork not distributed')
 def test_approved_helmets_unchanged(self):
  for team in TEAM_ORDER:
   a=(ROOT/f'assets/branding/helmets/extracted/{team}.png').read_bytes();b=(ROOT/f'assets/phase14/helmets/{team}.png').read_bytes();self.assertEqual(hashlib.sha256(a).digest(),hashlib.sha256(b).digest())
 def test_recommended_descriptions(self):
  self.assertEqual(len(BOOKS),12)
  self.assertIn('1 run / 3 pass',book_description(1));self.assertIn('1 run / 3 pass',book_description(7));self.assertIn('Dual RB',book_description(5))
  self.assertEqual(sum('Balanced' in book_description(i) for i in range(12)),9)
 def test_fullscreen_defaults_preserve_existing_choice(self):
  self.assertTrue(DEFAULTS['fullscreen'])
  with tempfile.TemporaryDirectory() as tmp:
   s=SettingsStore(Path(tmp));self.assertTrue(s.load()['fullscreen']);s.save({**DEFAULTS,'fullscreen':False});self.assertFalse(s.load()['fullscreen'])
 def test_display_scale_at_supported_resolutions(self):
  for width,height in ((1280,720),(1920,1080),(2560,1440),(3840,2160),(3440,1440)):
   scale=presentation_scale(width,height);self.assertGreaterEqual(scale,1);self.assertLessEqual(scale,1.55)
   self.assertLess(6*(125*scale+12)+40,width)
 def test_controller_command_loads_no_rom(self):
  self.assertEqual(command(Path('Mesen.exe'),Path('game.nes'),DEFAULTS,configure=True),['Mesen.exe','--tecmo-controller-setup'])
 def test_icon_sizes(self):
  with Image.open(ROOT/'assets/phase14/app.ico') as i:self.assertEqual(set(i.info['sizes']),{(x,x) for x in (16,24,32,48,64,128,256)})
if __name__=='__main__':unittest.main()
from unittest.mock import patch
from app.phase14 import matchup
class FakeVar:
 def __init__(self,value=None):self.value=value
 def set(self,value):self.value=value
 def get(self):return self.value
 def trace_add(self,*args):pass
class FakeWidget:
 instances=[]
 def __init__(self,*args,**kwargs):self.options=kwargs;self.command=kwargs.get('command');self.value='';self.handlers={};self.__class__.instances.append(self)
 def pack(self,*args,**kwargs):pass
 def grid(self,*args,**kwargs):pass
 def columnconfigure(self,*args,**kwargs):pass
 def configure(self,**kwargs):self.options.update(kwargs)
 def bind(self,event,callback):self.handlers[event]=callback
 def bind_all(self,event,callback):self.handlers[event]=callback
 def unbind_all(self,event):self.handlers.pop(event,None)
 def create_window(self,*args,**kwargs):return 1
 def yview(self,*args):pass
 def yview_scroll(self,*args):pass
 def bbox(self,*args):return (0,0,100,100)
 def itemconfigure(self,*args,**kwargs):pass
 def set(self,value):self.value=value
 def get(self):return self.value
 def current(self,index=None):
  values=self.options.get('values',[])
  if index is None:return values.index(self.value) if self.value in values else -1
  self.value=values[index]
 def invoke(self):
  if self.command:self.command()
class FakeApplication:
 root=object()
 manifest={'frontend_assets':{'emblem-512.png':'mock'}}
 def __init__(self):self.menu_buttons=[];self.buttons=[];self.started=None
 def clear(self):self.menu_buttons=[]
 def label(self,*args,**kwargs):return FakeWidget(*args,**kwargs)
 def button(self,parent,text,callback):
  b=FakeWidget(parent,text=text,command=callback);self.buttons.append((text,b));return b
 def highlight(self):pass
 def render_play_modes(self):pass
 def start_game(self,configure,match):self.started=match
class MatchScreenTests(unittest.TestCase):
 def test_graphical_cards_and_same_playbook(self):
  from pathlib import Path
  import json
  rows=json.loads((Path(__file__).resolve().parents[1]/'data/ratings/phase9/approved-264.json').read_text(encoding='utf8'))['entries']
  app=FakeApplication();FakeWidget.instances=[]
  with patch.object(matchup,'load_roster',return_value=rows),patch.object(matchup,'image',return_value=object()),patch.object(matchup.tk,'Frame',FakeWidget),patch.object(matchup.tk,'Label',FakeWidget),patch.object(matchup.tk,'Canvas',FakeWidget),patch.object(matchup.ttk,'Scrollbar',FakeWidget),patch.object(matchup.tk,'IntVar',FakeVar),patch.object(matchup.tk,'StringVar',FakeVar),patch.object(matchup.ttk,'Combobox',FakeWidget):
   matchup.render_matchup(app,'local');names=[name for name,_ in app.buttons]
   self.assertEqual(sum(any(name.startswith(t+'\n') for t in TEAM_ORDER) for name in names),12)
   self.assertIn('START GAME',names);start=next(b for name,b in app.buttons if name=='START GAME')
   combo=next(w for w in FakeWidget.instances if 'values' in w.options and len(w.options['values'])==13)
   combo.current(6);combo.handlers['<<ComboboxSelected>>'](None)
   app.buttons[1][1].invoke();combo.current(6);combo.handlers['<<ComboboxSelected>>'](None)
   start.invoke();self.assertEqual(app.started,('DEN',5,'JAX',5,'local'))
class ControllerMappingTests(unittest.TestCase):
 def test_directinput_uses_saved_bindings(self):
  from app.phase14.input import JoyInfo,bindings_mask
  j=JoyInfo();j.x=32768;j.y=32768;j.pov=0xffff;j.buttons=1<<3
  bindings=[('A',0x2013),('B',0x2014),('Up',0x2000)]
  self.assertEqual(bindings_mask(bindings,{0:j}),0x1000)
  j.y=0;self.assertEqual(bindings_mask(bindings,{0:j}),0x1001)
  self.assertEqual(bindings_mask(bindings,{}),0)
 def test_xinput_uses_configured_button_mapping(self):
  from app.phase14.input import xinput_mask
  self.assertEqual(xinput_mask([('A',0x100e)],0,0x2000),0x1000)
  self.assertEqual(xinput_mask([('A',0x100e)],0,0x1000),0)
  self.assertEqual(xinput_mask([],0,0x1000),0x1000)
 def test_clipboard_only_accepts_valid_friend_codes(self):
  from app.phase14.model import clipboard_friend_code
  self.assertEqual(clipboard_friend_code('abcd efgh jkmn pqrs'),'ABCD-EFGH-JKMN-PQRS')
  self.assertIsNone(clipboard_friend_code('a random clipboard sentence'))
class OnlineScreenTests(unittest.TestCase):
 def test_graphical_team_cards_and_clipboard_paste(self):
  from unittest.mock import patch,Mock
  from app.phase11.ui import Application
  root=ROOT/'builds/phase13/private-candidate-v1/inputs'
  class OnlineApp(FakeApplication):
   def __init__(self):
    super().__init__();self.root=Mock();self.root.clipboard_get.return_value='abcd efgh jkmn pqrs';self.buttons=[]
    self._tmp=tempfile.TemporaryDirectory();self.bundle=Path(self._tmp.name)/'payload.zip'
    import zipfile
    raw=(ROOT/'data/ratings/phase9/approved-264.json').read_bytes()
    with zipfile.ZipFile(self.bundle,'w') as z:z.writestr('runtime/phase12/approved-264.json',raw)
    self.manifest={'frontend_assets':{'test':'yes'},'online_endpoint':None,'files':{'runtime/phase12/approved-264.json':hashlib.sha256(raw).hexdigest()}}
   def online(self):pass
   def render_main(self):pass
  def forget(self):pass
  FakeWidget.pack_forget=forget
  app=OnlineApp();FakeWidget.instances=[]
  with patch('app.phase11.ui.messagebox.showerror',side_effect=AssertionError('Unexpected UI error')),patch('app.phase11.ui.tk.Frame',FakeWidget),patch('app.phase11.ui.tk.Canvas',FakeWidget),patch('app.phase11.ui.ttk.Scrollbar',FakeWidget),patch('app.phase11.ui.tk.Label',FakeWidget),patch('app.phase11.ui.tk.Entry',FakeWidget),patch('app.phase11.ui.tk.StringVar',FakeVar),patch('app.phase11.ui.ttk.Combobox',FakeWidget),patch('app.phase14.matchup.image',return_value=object()),patch('app.phase14.matchup.load_roster',return_value=json.loads((ROOT/'data/ratings/phase9/approved-264.json').read_text())['entries']),patch('app.phase11.ui.threading.Thread') as thread:
   Application.render_online(app,'guest')
   self.assertEqual([x[0] for x in app.buttons[:12]],list(TEAM_ORDER))
   entry=next(w for w in FakeWidget.instances if '<Button-1>' in w.handlers)
   entry.handlers['<Button-1>'](None);self.assertEqual(entry.options['textvariable'].get(),'ABCD-EFGH-JKMN-PQRS')
   app.root.clipboard_get.return_value='not a friend code';entry.handlers['<Button-1>'](None)
   self.assertEqual(entry.options['textvariable'].get(),'ABCD-EFGH-JKMN-PQRS');thread.assert_not_called()

class ErrorMessageTests(unittest.TestCase):
 def test_user_friendly_online_error(self):
  from app.phase14.model import friendly_online_error
  self.assertIn('expired',friendly_online_error('Room unavailable'))
  self.assertNotIn('traceback',friendly_online_error('Traceback technical detail'))
class OriginalImportTests(unittest.TestCase):
 @unittest.skipUnless((ROOT/'Tecmo Bowl (USA).nes').exists(),'User ROM is not included in the source checkout')
 def test_checked_import_preserves_original_and_rejects_overwrite(self):
  from app.phase14.imports import derive_playbooks
  original=ROOT/'Tecmo Bowl (USA).nes'
  with tempfile.TemporaryDirectory() as tmp:
   out=Path(tmp)/'derived.bin';before=hashlib.sha256(original.read_bytes()).hexdigest();result=derive_playbooks(original,out)
   self.assertEqual(result['length'],12*(248+32));self.assertEqual(hashlib.sha256(original.read_bytes()).hexdigest(),before)
   with self.assertRaises(FileExistsError):derive_playbooks(original,out)
   with self.assertRaises(ValueError):derive_playbooks(original,original)
   invalid=Path(tmp)/'bad.nes';invalid.write_bytes(b'not a ROM')
   with self.assertRaises(ValueError):derive_playbooks(invalid,Path(tmp)/'bad.bin')

class FirstRunControllerTests(unittest.TestCase):
 def test_new_pending_saved_skipped_and_cancel(self):
  from app.phase11.core import needs_controller_onboarding
  with tempfile.TemporaryDirectory() as tmp:
   home=Path(tmp);settings=home/'settings.json'
   self.assertTrue(needs_controller_onboarding(home,settings))
   settings.write_text('{}');(home/'first-run-pending.json').write_text('{"controller_setup":"pending","version":2}')
   self.assertTrue(needs_controller_onboarding(home,settings))
   path=home/'runtime/mesen-2.2.1/settings.json';path.parent.mkdir(parents=True)
   path.write_text(json.dumps({'Nes':{'Port1':{'Mapping1':dict.fromkeys(('A','B','Up','Down','Left','Right','Start','Select'),1)}}}))
   self.assertTrue(needs_controller_onboarding(home,settings)) # cancelled setup cannot become a save on restart
   for value in ('saved','skipped'):
    (home/'first-run.json').write_text(json.dumps({'controller_setup':value}));self.assertFalse(needs_controller_onboarding(home,settings))
 def test_migrates_existing_legacy_mapping_only_when_complete(self):
  from app.phase11.core import needs_controller_onboarding
  with tempfile.TemporaryDirectory() as tmp:
   home=Path(tmp);pending=home/'first-run-pending.json';pending.write_text('legacy malformed')
   settings=home/'settings.json';path=home/'runtime/mesen-2.2.1/settings.json';path.parent.mkdir(parents=True)
   path.write_text(json.dumps({'Nes':{'Port1':{'Mapping1':{'A':1}}}}));self.assertTrue(needs_controller_onboarding(home,settings))
   mapping=dict.fromkeys(('A','B','Up','Down','Left','Right','Start','Select'),1)
   path.write_text(json.dumps({'Nes':{'Port1':{'Mapping1':mapping}}}));before=path.read_bytes()
   self.assertFalse(needs_controller_onboarding(home,settings));self.assertEqual(path.read_bytes(),before)
   self.assertEqual(json.loads((home/'first-run.json').read_text())['source'],'existing-mapping')
 def test_setup_return_code_only_accepts_saved(self):
  from unittest.mock import Mock,patch
  from app.phase11.ui import Application
  for code,saved in ((42,True),(0,False),(1,False)):
   with self.subTest(code=code),tempfile.TemporaryDirectory() as tmp:
    a=Mock();a.session.poll.return_value=code;a.configuring=True;a.new_install=True;a.home=Path(tmp)
    with patch('app.phase11.ui.messagebox.showerror') as error:
     Application.poll_session(a)
     self.assertEqual(error.call_count,1 if code==1 else 0)
    self.assertEqual((a.home/'first-run.json').exists(),saved)
    self.assertEqual(a.new_install,not saved)
    (a.render_main if saved else a.render_welcome).assert_called_once()

 def test_saving_after_skipping_onboarding_marks_setup_saved(self):
  from unittest.mock import Mock
  from app.phase11.ui import Application
  with tempfile.TemporaryDirectory() as tmp:
   a=Mock();a.session.poll.return_value=42;a.configuring=True;a.new_install=False;a.home=Path(tmp)
   (a.home/'first-run.json').write_text('{"controller_setup":"skipped"}')
   Application.poll_session(a)
   self.assertEqual(json.loads((a.home/'first-run.json').read_text())['controller_setup'],'saved')
   a.render_main.assert_called_once()

 def test_setup_uses_separate_executable_game_identity_preserved(self):
  from unittest.mock import Mock
  from app.phase11.core import GameSession
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);game=root/'Mesen.exe';setup=root/'MesenControllerSetup.exe';rom=root/'game.nes'
   for p in (game,setup,rom):p.touch()
   child=Mock();child.poll.return_value=0;factory=Mock(return_value=child);session=GameSession(factory)
   session.start(game,rom,root,DEFAULTS,configure=True)
   self.assertEqual(factory.call_args.args[0],[str(root/'controller-setup'/setup.name),'--tecmo-controller-setup'])
   session.start(game,rom,root,DEFAULTS)
   self.assertEqual(factory.call_args.args[0][0],str(game))

class CompletePersonnelTests(unittest.TestCase):
 def test_team_card_city_and_nickname_are_never_wrapped(self):
  from app.phase14.model import team_card_text,TEAM_NAMES
  for team,name in TEAM_NAMES.items():
   lines=team_card_text(team).split('\n')
   self.assertEqual(len(lines),3);self.assertEqual(lines[0],team);self.assertEqual(' '.join(lines[1:]),name)
  self.assertEqual(team_card_text('JAX'),'JAX\nJacksonville\nJaguars')
  self.assertEqual(team_card_text('NYJ'),'NYJ\nNew York\nJets')
  self.assertEqual(team_card_text('SF'),'SF\nSan Francisco\n49ers')
  self.assertEqual(team_card_text('GB'),'GB\nGreen Bay\nPackers')
 def test_each_team_and_playbook_has_nine_approved_players_per_unit(self):
  from app.phase14.model import personnel_units,OFFENSE_STANDARD,OFFENSE_DUAL_RB,DEFENSE
  rows=json.loads((ROOT/'data/ratings/phase9/approved-264.json').read_text(encoding='utf8'))['entries']
  for team in TEAM_ORDER:
   lookup={row['role']:row['player'] for row in rows if row['team']==team}
   for book in range(12):
    offense,defense=personnel_units(rows,team,book)
    self.assertEqual(tuple(k for k,_ in offense),OFFENSE_DUAL_RB if book==5 else OFFENSE_STANDARD)
    self.assertEqual(tuple(k for k,_ in defense),DEFENSE)
    self.assertEqual(len(offense),9);self.assertEqual(len(defense),9)
    self.assertTrue(all(lookup[role]==name for role,name in offense+defense))
