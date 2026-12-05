from pathlib import Path
import json,unittest
from unittest.mock import patch
from app.phase11.ui import Application
from app.phase12.defaults import DEFAULTS
ROOT=Path(__file__).resolve().parents[1]
class Widget:
 def __init__(self,*a,**kw):self.command=kw.get('command');self.attrs=kw
 def pack(self,*a,**k):pass
 def configure(self,**kw):self.attrs.update(kw)
 def bind(self,*args):pass
 def invoke(self):
  if self.command:self.command()
class Combo(Widget):
 instances=[]
 def __init__(self,*a,**kw):super().__init__(*a,**kw);self.value='';self.handlers={};self.instances.append(self)
 def bind(self,event,callback):self.handlers[event]=callback
 def set(self,v):self.value=v
 def get(self):return self.value
 def current(self,index=None):
  values=self.attrs.get('values',[])
  if index is not None:self.value=values[index];return
  return values.index(self.value) if self.value in values else -1
 def cget(self,key):return self.attrs.get(key)
 def event_generate(self,event):
  if event in self.handlers:self.handlers[event](None)
 def focus_set(self):pass
class Var:
 def __init__(self,value=''):self.value=value
 def set(self,v):self.value=v
 def get(self):return self.value
@unittest.skipUnless((ROOT/'builds/phase12/private-candidate-v1/inputs/private-payload.zip').exists(),'Private packaged resources required')
class MatchUiTests(unittest.TestCase):
 def test_independent_dropdowns_and_cpu_default(self):
  class Stub:
   root=Widget();selected=0;modal=False
   bundle=ROOT/'builds/phase12/private-candidate-v1/inputs/private-payload.zip'
   manifest=json.loads((ROOT/'builds/phase12/private-candidate-v1/inputs/version-manifest.json').read_text())
   menu_buttons=[]
   def clear(self):self.menu_buttons=[]
   def label(self,*a,**kw):return Widget()
   def button(self,parent,text,callback):return Widget(command=callback)
   def highlight(self):pass
   def render_play_modes(self):pass
   def start_game(self,configure,match):self.match=match
  with patch('app.phase11.ui.tk.Frame',Widget),patch('app.phase11.ui.tk.StringVar',Var),patch('app.phase11.ui.ttk.Combobox',Combo):
   Combo.instances=[];x=Stub();Application.render_matchup(x,'local');self.assertEqual(len(x.menu_buttons),6)
   t1,b1,t2,b2=Combo.instances
   self.assertEqual(t1.get(),'Denver Broncos');self.assertEqual(t2.get(),'Jacksonville Jaguars')
   self.assertEqual(len(t1.cget('values')),12);self.assertEqual(len(t2.cget('values')),12)
   self.assertIn('Buffalo Bills',t1.cget('values'));self.assertIn('Buffalo Bills',t2.cget('values'))
   self.assertEqual(t1.attrs['height'],12);self.assertEqual(b1.attrs['height'],13)
   with patch('app.phase11.ui.messagebox.showinfo') as notice:
    t1.set('Jacksonville Jaguars');t1.event_generate('<<ComboboxSelected>>')
    notice.assert_called_once();self.assertEqual(t1.get(),'Denver Broncos')
   self.assertEqual(len(b1.cget('values')),13)
   b1.current(2);b1.event_generate('<<ComboboxSelected>>');b2.current(1);b2.event_generate('<<ComboboxSelected>>');x.menu_buttons[4].invoke()
   self.assertEqual(x.match,('DEN',1,'JAX',0,'local'))
   t1.set('New York Jets');t1.event_generate('<<ComboboxSelected>>');self.assertEqual(b1.current(),0)
   self.assertEqual(b2.current(),1);self.assertIn('New York Jets',t2.cget('values'))
   t1.set('Buffalo Bills');t1.event_generate('<<ComboboxSelected>>');x.menu_buttons[4].invoke()
   self.assertEqual(x.match,('BUF',DEFAULTS['BUF'],'JAX',0,'local'))
   Combo.instances=[];x=Stub();Application.render_matchup(x,'cpu');self.assertEqual(len(x.menu_buttons),5)
   self.assertEqual(Combo.instances[3].attrs['state'],'disabled');x.menu_buttons[3].invoke()
   self.assertEqual(x.match,('DEN',DEFAULTS['DEN'],'JAX',DEFAULTS['JAX'],'cpu'))
@unittest.skipUnless((ROOT/'builds/phase13/private-candidate-v1/inputs/private-payload.zip').exists(),'Private Phase 13 resources required')
class OnlineUiTests(unittest.TestCase):
 def test_online_form_offers_real_room_controls(self):
  class Stub:
   root=Widget();selected=0;modal=False;home=ROOT/'builds/phase13/nonexistent-test-home'
   bundle=ROOT/'builds/phase13/private-candidate-v1/inputs/private-payload.zip'
   manifest=json.loads((ROOT/'builds/phase13/private-candidate-v1/inputs/version-manifest.json').read_text())
   buttons=[];menu_buttons=[]
   def highlight(self):pass
   def clear(self):self.menu_buttons=[]
   def label(self,*a,**kw):return Widget()
   def button(self,parent,text,callback):self.buttons.append(text);return Widget(command=callback)
   def render_main(self):pass
  with patch('app.phase11.ui.tk.Frame',Widget),patch('app.phase11.ui.tk.Entry',Widget),patch('app.phase11.ui.tk.StringVar',Var),patch('app.phase11.ui.ttk.Combobox',Combo):
   x=Stub();x.buttons=[];Combo.instances=[];Application.render_online(x)
   self.assertEqual(x.buttons,['HOST GAME','JOIN GAME','READY','COPY FRIEND CODE','BACK'])
   self.assertEqual(len(Combo.instances[0].cget('values')),12);self.assertEqual(len(Combo.instances[1].cget('values')),13)
if __name__=='__main__':unittest.main()
