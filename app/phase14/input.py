"""Best-effort WinMM polling of the user's existing Mesen DirectInput bindings."""
from __future__ import annotations
import ctypes,json,time
ACTION_MASK={'Up':1,'Down':2,'Left':4,'Right':8,'Start':16,'A':0x1000,'B':0x2000}
class JoyInfo(ctypes.Structure):
 _fields_=[(n,ctypes.c_uint32) for n in ('size','flags','x','y','z','r','u','v','buttons','number','pov','reserved1','reserved2')]
def pressed(code,state):
 if code==0:return state.y<16384
 if code==1:return state.y>49151
 if code==2:return state.x<16384
 if code==3:return state.x>49151
 if 12<=code<=15:
  if state.pov==0xffff:return False
  degree=state.pov%36000
  return ((degree>=31500 or degree<=4500) if code==12 else (13500<=degree<=22500) if code==13 else (4500<=degree<=13500) if code==14 else (22500<=degree<=31500))
 if 16<=code<48:return bool(state.buttons & (1<<(code-16)))
 return False
def bindings_mask(bindings,states):
 mask=0
 for action,code in bindings:
  if type(code) is not int or not 0x2000<=code<0x3000:continue
  port=(code-0x2000)//0x100;button=(code-0x2000)%0x100
  if port in states and pressed(button,states[port]):mask|=ACTION_MASK.get(action,0)
 return mask
def xinput_mask(bindings,port,buttons):
 mapped=[(action,code) for action,code in bindings if type(code) is int and 0x1000<=code<0x2000 and (code-0x1000)//0x100==port]
 if not mapped:return buttons
 mask=0
 for action,code in mapped:
  index=(code-0x1000)%0x100
  if 1<=index<=16 and buttons & (1<<(index-1)):mask|=ACTION_MASK.get(action,0)
 return mask
class WinMMInput:
 def __init__(self,path):
  self.path=path;self.lib=None;self.bindings=[];self.stamp=None;self.checked=0
  try:self.lib=ctypes.WinDLL('winmm')
  except (OSError,AttributeError):pass
 def reload(self):
  try:
   stamp=self.path.stat().st_mtime_ns
   if stamp==self.stamp:return
   cfg=json.loads(self.path.read_text(encoding='utf-8-sig'));port=cfg.get('Nes',{}).get('Port1',{});self.bindings=[]
   for i in range(1,5):
    mapping=port.get('Mapping'+str(i),{})
    for name in ACTION_MASK:
     if type(mapping.get(name)) is int:self.bindings.append((name,mapping[name]))
   self.stamp=stamp
  except (OSError,ValueError,TypeError,AttributeError):self.bindings=[]
 def poll(self):
  if not self.lib:return 0
  if time.monotonic()-self.checked>2:self.checked=time.monotonic();self.reload()
  ports={(value-0x2000)//0x100 for _,value in self.bindings if 0x2000<=value<0x3000};states={}
  for port in ports:
   state=JoyInfo();state.size=ctypes.sizeof(state);state.flags=0xff
   if self.lib.joyGetPosEx(port,ctypes.byref(state))==0:states[port]=state
  return bindings_mask(self.bindings,states)
