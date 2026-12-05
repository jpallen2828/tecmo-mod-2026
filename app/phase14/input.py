"""Best-effort WinMM polling of the user's existing Mesen DirectInput bindings."""
from __future__ import annotations
import ctypes,json,time,sys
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

def macos_bindings_mask(bindings,states):
 """Map Mesen's GameController indices to launcher menu actions."""
 mask=0
 for action,code in bindings:
  if type(code) is not int or not 0x1000<=code<0x2400:continue
  port,index=divmod(code-0x1000,0x100)
  if port<len(states) and index in states[port]:mask|=ACTION_MASK.get(action,0)
 return mask

class MacOSInput(WinMMInput):
 """Poll the same GameController elements used by Mesen's macOS backend."""
 def __init__(self,path):
  self.path=path;self.bindings=[];self.stamp=None;self.checked=0;self.deadzone=0.4
  self.framework=ctypes.CDLL('/System/Library/Frameworks/GameController.framework/GameController')
  self.objc=ctypes.CDLL('/usr/lib/libobjc.A.dylib')
  self.objc.objc_getClass.argtypes=[ctypes.c_char_p];self.objc.objc_getClass.restype=ctypes.c_void_p
  self.objc.sel_registerName.argtypes=[ctypes.c_char_p];self.objc.sel_registerName.restype=ctypes.c_void_p
  ptr=ctypes.c_void_p
  self.object=ctypes.CFUNCTYPE(ptr,ptr,ptr)(('objc_msgSend',self.objc))
  self.indexed=ctypes.CFUNCTYPE(ptr,ptr,ptr,ctypes.c_ulong)(('objc_msgSend',self.objc))
  self.count=ctypes.CFUNCTYPE(ctypes.c_ulong,ptr,ptr)(('objc_msgSend',self.objc))
  self.boolean=ctypes.CFUNCTYPE(ctypes.c_bool,ptr,ptr)(('objc_msgSend',self.objc))
  self.floating=ctypes.CFUNCTYPE(ctypes.c_float,ptr,ptr)(('objc_msgSend',self.objc))
  self.selectors={}
 def sel(self,name):
  if name not in self.selectors:self.selectors[name]=self.objc.sel_registerName(name.encode('ascii'))
  return self.selectors[name]
 def get(self,obj,name):return self.object(obj,self.sel(name)) if obj else None
 def pressed(self,obj):return bool(obj and self.boolean(obj,self.sel('isPressed')))
 def axis(self,obj):return self.floating(obj,self.sel('value')) if obj else 0.0
 def reload(self):
  super().reload()
  try:
   value=json.loads(self.path.read_text(encoding='utf-8-sig')).get('Input',{}).get('ControllerDeadzoneSize',2)
   self.deadzone=(0.2,0.3,0.4,0.5,0.6)[value] if type(value) is int and 0<=value<=4 else 0.4
  except (OSError,ValueError,TypeError,AttributeError):self.deadzone=0.4
 def poll(self):
  if time.monotonic()-self.checked>2:self.checked=time.monotonic();self.reload()
  pool=self.get(self.objc.objc_getClass(b'NSAutoreleasePool'),'alloc');pool=self.get(pool,'init')
  try:
   controllers=self.get(self.objc.objc_getClass(b'GCController'),'controllers');states=[]
   for i in range(self.count(controllers,self.sel('count')) if controllers else 0):
    controller=self.indexed(controllers,self.sel('objectAtIndex:'),i);pad=self.get(controller,'extendedGamepad')
    if not pad:continue
    pressed=set()
    for idx,name in enumerate(('buttonA','buttonB','buttonX','buttonY','leftShoulder','rightShoulder','buttonMenu','buttonOptions')):
     if self.pressed(self.get(pad,name)):pressed.add(idx)
    dpad=self.get(pad,'dpad')
    for idx,name in enumerate(('up','down','left','right'),8):
     if self.pressed(self.get(dpad,name)):pressed.add(idx)
    for idx,name in enumerate(('leftTrigger','rightTrigger','leftThumbstickButton','rightThumbstickButton'),12):
     if self.pressed(self.get(pad,name)):pressed.add(idx)
    for offset,name in ((16,'leftThumbstick'),(20,'rightThumbstick')):
     stick=self.get(pad,name);x=self.axis(self.get(stick,'xAxis'));y=self.axis(self.get(stick,'yAxis'))
     if x>self.deadzone:pressed.add(offset)
     if x< -self.deadzone:pressed.add(offset+1)
     if y>self.deadzone:pressed.add(offset+2)
     if y< -self.deadzone:pressed.add(offset+3)
    states.append(pressed)
   return macos_bindings_mask(self.bindings,states)
  finally:self.get(pool,'drain')

def platform_gamepad(path):
 return MacOSInput(path) if sys.platform=='darwin' else WinMMInput(path)
