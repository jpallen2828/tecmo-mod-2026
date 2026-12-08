"""Exercise the lobby callbacks without creating any graphical windows."""
import json
import zipfile
from unittest.mock import Mock, patch

from app.phase11.core import digest
from app.phase11.ui import Application
from app.phase14.model import DEFENSE, OFFENSE_DUAL_RB, OFFENSE_STANDARD
from app.phase12.defaults import DEFAULTS


class Var:
    def __init__(self, value=''): self.value=value; self.listeners=[]
    def get(self): return self.value
    def set(self, value):
        self.value=value
        for callback in self.listeners: callback('name','index','write')
    def trace_add(self, mode, callback): self.listeners.append(callback)


class Widget:
    def __init__(self, *args, **kwargs): self.attrs=kwargs; self.handlers={}; self.command=kwargs.get('command')
    def pack(self, *args, **kwargs): pass
    def configure(self, **kwargs): self.attrs.update(kwargs)
    def bind(self, name, callback): self.handlers[name]=callback
    def set(self, *args): pass
    def yview(self, *args): pass
    def create_window(self, *args, **kwargs): return 1
    def bbox(self, *args): return (0,0,1,1)
    def itemconfigure(self, *args, **kwargs): pass
    def invoke(self):
        if self.command:self.command()


class Entry(Widget):
    last=None
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs); Entry.last=self


class Combo(Widget):
    def __init__(self, *args, **kwargs): super().__init__(*args, **kwargs); self.index=-1
    def current(self, index=None):
        if index is not None: self.index=index
        return self.index


class Root:
    def __init__(self, clipboard): self.clipboard=clipboard
    def clipboard_get(self): return self.clipboard
    def after(self, delay, callback): callback()


def test_valid_auto_paste_joins_once_and_invalid_input_does_not_join(tmp_path):
    roles=set(DEFENSE+OFFENSE_STANDARD+OFFENSE_DUAL_RB)
    roster={'entries':[{'team':team,'role':role,'player':team+' '+role} for team in ('DEN','JAX') for role in roles]}
    raw=json.dumps(roster).encode();bundle=tmp_path/'payload.zip';name='runtime/phase12/approved-264.json'
    with zipfile.ZipFile(bundle,'w') as z:z.writestr(name,raw)
    class App:
        def __init__(self):
            self.root=Root('ABCD-EFGH-JKLM-NPQR');self.home=tmp_path;self.bundle=bundle
            self.manifest={'files':{name:digest(raw)},'online_endpoint':'wss://rooms.example.org/'}
            self.settings={};self.menu_buttons=[];self.selected=0;self.buttons={}
        def clear(self):self.menu_buttons=[]
        def label(self,*args,**kwargs):return Widget()
        def button(self,parent,text,callback):
            result=Widget(command=callback);self.buttons[text]=result;return result
        def highlight(self):pass
        def render_main(self):pass
    class DeferredThread:
        instances=[]
        def __init__(self,target,daemon):self.target=target;self.instances.append(self)
        def start(self):pass
    app=App();controller=Mock()
    with patch('app.phase11.ui.tk.Frame',Widget),patch('app.phase11.ui.tk.Entry',Entry), \
         patch('app.phase11.ui.tk.Canvas',Widget),patch('app.phase11.ui.ttk.Scrollbar',Widget), \
         patch('app.phase11.ui.tk.StringVar',Var),patch('app.phase11.ui.ttk.Combobox',Combo), \
         patch('app.phase11.ui.threading.Thread',DeferredThread), \
         patch('app.phase11.ui.prepare',return_value=('exe','rom','runtime')), \
         patch('app.phase13.coordinator.OnlineCoordinator',return_value=controller):
        DeferredThread.instances=[];Application.render_online(app,'guest')
        invite=Entry.last.attrs['textvariable']
        invite.set('invalid');assert not DeferredThread.instances
        Entry.last.handlers['<Button-1>']()
        assert invite.get()=='ABCD-EFGH-JKLM-NPQR'
        assert len(DeferredThread.instances)==1
        app.buttons['JOIN GAME'].invoke();invite.set('ABCD-EFGH-JKLM-NPQS')
        assert len(DeferredThread.instances)==1
        DeferredThread.instances[0].target()
        controller.start.assert_called_once_with('wss://rooms.example.org/','guest','ABCD-EFGH-JKLM-NPQR','JAX',DEFAULTS['JAX'])


def test_lan_invite_auto_paste_starts_only_lan_connection(tmp_path):
    from app.phase13.lan import LanInvite
    from app.phase13.protocol import token
    roles=set(DEFENSE+OFFENSE_STANDARD+OFFENSE_DUAL_RB)
    roster={'entries':[{'team':team,'role':role,'player':team+' '+role} for team in ('DEN','JAX') for role in roles]}
    raw=json.dumps(roster).encode();bundle=tmp_path/'payload.zip';name='runtime/phase12/approved-264.json'
    with zipfile.ZipFile(bundle,'w') as z:z.writestr(name,raw)
    code=LanInvite('192.168.1.25',50000,token(),'ABCD-EFGH-JKLM-NPQR').encode()
    class App:
        def __init__(self):
            self.root=Root(code);self.home=tmp_path;self.bundle=bundle
            self.manifest={'files':{name:digest(raw)},'online_endpoint':'wss://rooms.example.org/'}
            self.settings={};self.menu_buttons=[];self.selected=0;self.buttons={}
        def clear(self):self.menu_buttons=[]
        def label(self,*args,**kwargs):return Widget()
        def button(self,parent,text,callback):
            result=Widget(command=callback);self.buttons[text]=result;return result
        def highlight(self):pass
        def render_main(self):pass
    class DeferredThread:
        instances=[]
        def __init__(self,target,daemon):self.target=target;self.instances.append(self)
        def start(self):pass
    app=App();controller=Mock()
    with patch('app.phase11.ui.tk.Frame',Widget),patch('app.phase11.ui.tk.Entry',Entry), \
         patch('app.phase11.ui.tk.Canvas',Widget),patch('app.phase11.ui.ttk.Scrollbar',Widget), \
         patch('app.phase11.ui.tk.StringVar',Var),patch('app.phase11.ui.ttk.Combobox',Combo), \
         patch('app.phase11.ui.threading.Thread',DeferredThread), \
         patch('app.phase11.ui.prepare',return_value=('exe','rom','runtime')), \
         patch('app.phase13.coordinator.OnlineCoordinator',return_value=controller):
        DeferredThread.instances=[];Application.render_online(app,'guest',lan=True)
        invite=Entry.last.attrs['textvariable'];invite.set('invalid');assert not DeferredThread.instances
        Entry.last.handlers['<Button-1>']();assert invite.get()==code
        assert len(DeferredThread.instances)==1
        app.buttons['JOIN GAME'].invoke();assert len(DeferredThread.instances)==1
        DeferredThread.instances[0].target()
        controller.start.assert_called_once_with('wss://rooms.example.org/','guest',code,'JAX',DEFAULTS['JAX'],lan=True)
