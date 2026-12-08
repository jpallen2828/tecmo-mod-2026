"""Parent-side private lobby and in-process MesenCE session orchestration."""
from __future__ import annotations
import asyncio,hashlib,hmac,os,secrets,socket,tempfile,threading
from pathlib import Path
from app.phase11.core import GameSession,atomic_write
from app.phase12.session import prepare_session
from .bridge import host_bridge,guest_listener,forward
from .client import RoomClient
from .protocol import canonical,parse_control,token

class OnlineCoordinator:
 def __init__(self,home,resources,manifest,settings,notify,headless=False,v3_approved=None):
  self.home=home;self.exe,self.baseline,self.runtime=resources;self.manifest=manifest;self.settings=settings;self.notify=notify
  from .compatibility_v3 import APPROVED_RUNTIMES
  self.headless=headless;self.ipc_peer=None;self.ipc_lock=None;self.v3_approved=APPROVED_RUNTIMES if v3_approved is None else v3_approved
  self.session=GameSession(lockfile=home/'game-session.lock');self.loop=None;self.room=None;self.task=None;self.state=None;self.match=None;self.sent_identity=None;self.sent_prepared=None;self.closed=False;self.want_ready=False;self.confirmed_ready=False
 def emit(self,kind,**data):self.notify(kind,data)
 def start(self,url,role,invite,team,book,lan=False):
  def run():
   try:asyncio.run(self._run(url,role,invite,team,book,lan))
   except asyncio.CancelledError:pass
   except Exception as exc:self.emit('error',message=str(exc))
   finally:self.emit('finished')
  self.thread=threading.Thread(target=run,daemon=True);self.thread.start()
 def submit(self,method,*args):
  if self.loop and self.room and not self.closed:
   if method=='ready':self.want_ready=bool(args[0])
   elif method=='selection':self.want_ready=False;self.confirmed_ready=False
   fut=asyncio.run_coroutine_threadsafe(getattr(self.room,method)(*args),self.loop)
   def done(f):
    try:f.result()
    except Exception as exc:self.emit('error',message=str(exc))
   fut.add_done_callback(done)
 def cancel(self):
  self.closed=True
  if self.loop and not self.loop.is_closed():
   def stop():
    if self.task:self.task.cancel()
   try:self.loop.call_soon_threadsafe(stop)
   except RuntimeError:pass
 def shutdown(self):
  self.cancel()
  thread=getattr(self,'thread',None)
  if thread and thread is not threading.current_thread():thread.join(timeout=1)
  self.session.stop()
  if thread and thread is not threading.current_thread():thread.join(timeout=2)
 async def test_command(self,command):
  if not self.headless or self.ipc_peer is None:raise ValueError('Headless test control is unavailable')
  reader,writer=self.ipc_peer
  async with self.ipc_lock:
   writer.write((command+'\n').encode('ascii'));await writer.drain()
   return (await asyncio.wait_for(reader.readline(),10)).decode('ascii').strip()
 async def _run(self,url,role,invite,team,book,lan=False):
  self.loop=asyncio.get_running_loop();self.task=asyncio.current_task()
  if self.closed:return
  self.emit('status',message='Connecting…')
  retry=lambda message:self.emit('status',message=message)
  from .compatibility_v3 import PROTOCOL_V3
  protocol=self.manifest.get('online_protocol')
  if protocol==PROTOCOL_V3 and not self.v3_approved:raise ValueError('No approved v3 emulator runtimes configured')
  opts={'protocol':PROTOCOL_V3,'approved':self.v3_approved} if protocol==PROTOCOL_V3 else {}
  lan_server=None;lan_info=None
  try:
   if lan:
    from .lan import start_lan_server,parse_lan_invite,client_context,LanInvite
    if protocol!=PROTOCOL_V3:raise ValueError('LAN play requires the current game version')
    if role=='host':
     lan_server,address,port,secret,context=await start_lan_server(self.home,self.v3_approved)
     url=f'wss://127.0.0.1:{port}/';lan_info=(address,port,secret)
    else:
     ticket=parse_lan_invite(invite);url=f'wss://{ticket.address}:{ticket.port}/';context=client_context(ticket.secret,ticket.address);invite=ticket.room
    opts['ssl_context']=context;opts['no_proxy']=True
   local=url.startswith('ws://127.0.0.1') or url.startswith('ws://localhost') or url.startswith('ws://[::1]')
   self.room=await (RoomClient.host(url,local,on_retry=retry,**opts) if role=='host' else RoomClient.join(url,invite,local,on_retry=retry,**opts))
   room_invite=self.room.invite if role=='host' else None
   if lan_info:room_invite=LanInvite(*lan_info,room_invite).encode()
   self.emit('room',role=role,invite=room_invite)
   await self.room.selection(team,book)
   while True:
    state=await self.room.receive()
    if state['type']=='selection_rejected':
     current=self.state['selections'].get(role) if self.state else None
     self.emit('selection_rejected',message=state['message'],selection=current);continue
    self.state=state;self.emit('state',state=state)
    own_ready=state['ready'].get(role,False)
    if self.confirmed_ready and not own_ready:self.want_ready=False
    self.confirmed_ready=own_ready
    selections=state['selections']
    if not all(state['ready'].get(r) is True for r in ('host','guest')):self.sent_prepared=None
    if len(selections)==2:
     h=selections['host'];g=selections['guest']
     v3={'platform':self.manifest['runtime_platform'],'executable':self.manifest['runtime_executable'],'inventory':self.manifest['runtime_inventory'],'approved':self.v3_approved} if protocol==PROTOCOL_V3 else None
     mac_v2={'executable':self.manifest['runtime_executable'],'inventory':self.manifest['runtime_inventory']} if protocol=='tecmo-online-v2' and self.manifest.get('runtime_platform')=='macos-x64' else None
     match=prepare_session(self.home,self.baseline,self.runtime,h['team'],h['playbook'],g['team'],g['playbook'],'online',self.manifest['graphics_manifest_sha256'],self.manifest['emulator_sha256'],300 if self.headless else 100,online_v3=v3,online_macos_v2=mac_v2)
     self.match=match;identity=match[2]['online_identity'];identifier=canonical(identity)
     if self.sent_identity!=identifier:
      self.sent_identity=identifier;self.sent_prepared=None;await self.room.identity(identity);continue
     if state['identity_mismatches']:
      self.emit('status',message='Compatibility mismatch: '+', '.join(state['identity_mismatches']))
     elif self.want_ready and state['verified'] and all(state['ready'].get(r) is True for r in ('host','guest')):
      identity_config=canonical(match[2])
      if self.sent_prepared!=identity_config:
       self.sent_prepared=identity_config;self.emit('status',message='Verifying match…');await self.room.prepared(match[2])
    if state['relay']:
     if self.match is None or not self.want_ready or not state['verified'] or not all(state['ready'].get(r) is True for r in ('host','guest')) or self.sent_prepared!=canonical(self.match[2]):raise ValueError('Match readiness was not authorized')
     await self._play(role,self.room.invite,self.match)
     return
  finally:
   self.closed=True
   if self.room:await self.room.close()
   if lan_server is not None:lan_server.close();await lan_server.wait_closed()
 async def _play(self,role,invite,match):
  self.emit('status',message='Synchronizing game…')
  ws=self.room.ws;rom,script,config,_=match
  password=hmac.new(invite.encode('ascii'),b'tecmo-native-netplay-password-v1',hashlib.sha256).hexdigest()
  loop=asyncio.get_running_loop();accepted=loop.create_future();secret=token()
  async def ipc_handler(reader,writer):
   try:
    auth=(await asyncio.wait_for(reader.readline(),10)).decode('ascii').strip()
    if not hmac.compare_digest(auth,'AUTH '+secret) or accepted.done():writer.close();return
    writer.write(b'OK\n');await writer.drain();accepted.set_result((reader,writer))
   except Exception:
    writer.close()
  ipc=await asyncio.start_server(ipc_handler,'127.0.0.1',0);guest_server=None;bridge_task=None;monitor_task=None;ipc_peer=None;ipc_lock=asyncio.Lock();self.ipc_lock=ipc_lock;pending_hash={};pending_ping={}
  try:
   if role=='host':
    with socket.socket() as s:s.bind(('127.0.0.1',0));native_port=s.getsockname()[1]
   else:
    guest_server,guest_accepted,native_port=await guest_listener()
   group={'BUF':0,'BAL':1,'JAX':2,'DEN':3,'SEA':4,'NYJ':5,'CIN':6,'SF':7,'DET':8,'GB':9,'CHI':10,'MIN':11}
   fd,name=tempfile.mkstemp(prefix='tecmo-online-',suffix='.tnp');os.close(fd);path=Path(name)
   data='\n'.join((role,str(ipc.sockets[0].getsockname()[1]),secret,str(native_port),password,str(group[config['participants'][0]['team']]),str(group[config['participants'][1]['team']])))+'\n'
   atomic_write(path,data.encode('ascii'))
   self.session.start(self.exe,rom,self.runtime,self.settings,script=script if role=='host' else None,online_config=path,headless=self.headless)
   ipc_peer=await asyncio.wait_for(accepted,50);path.unlink(missing_ok=True);self.ipc_peer=ipc_peer;reader,writer=ipc_peer
   async def ipc_command(command):
    async with ipc_lock:
     writer.write((command+'\n').encode('ascii'));await writer.drain()
     return (await asyncio.wait_for(reader.readline(),10)).decode('ascii').strip()
   if role=='host':
    status=(await asyncio.wait_for(reader.readline(),50)).decode('ascii').strip()
    if status!='HOST_READY':raise RuntimeError('Host synchronization failed: '+status)
    async def monitor():
     while True:
      await asyncio.sleep(5)
      if pending_ping:raise RuntimeError('Opponent did not respond to the connection check')
      nonce=secrets.token_hex(8);pending_ping[nonce]=loop.time();await ws.send(canonical({'type':'peer_ping','nonce':nonce}))
      if pending_hash:raise RuntimeError('Opponent did not complete the state check')
      current=await ipc_command('CURRENT');parts=current.split()
      if len(parts)!=2 or parts[0]!='CURRENT':raise RuntimeError('Could not read emulator frame')
      frame=max(0,int(parts[1])-180);local=await ipc_command('FRAME '+str(frame));parts=local.split()
      if len(parts)!=3 or parts[0]!='FRAME':continue
      pending_hash[frame]=int(parts[2]);await ws.send(canonical({'type':'hash_challenge','frame':frame}))
    async def host_control(text):
     nonlocal monitor_task
     msg=parse_control(text)
     if msg=={'type':'guest_synced'}:
      reply=await ipc_command('GO')
      if reply!='PLAYING':raise RuntimeError('Host failed to start: '+reply)
      await ws.send(canonical({'type':'host_playing'}));self.emit('playing')
      monitor_task=asyncio.create_task(monitor());return
     if set(msg)=={'type','nonce'} and msg['type']=='peer_pong' and msg['nonce'] in pending_ping:
      elapsed=round((loop.time()-pending_ping.pop(msg['nonce']))*1000);self.emit('latency',milliseconds=elapsed)
      await ipc_command('LATENCY '+str(min(elapsed,60000)));return
     if set(msg)=={'type','frame','hash'} and msg['type']=='hash_reply' and msg['frame'] in pending_hash:
      local=pending_hash.pop(msg['frame'])
      if msg['hash'] is not None and msg['hash']!=local:raise RuntimeError('Game state synchronization mismatch')
      if msg['hash'] is not None:self.emit('verified',frame=msg['frame'])
      return
     raise ValueError('Unexpected relay control')
    bridge_task=asyncio.create_task(host_bridge(ws,native_port,host_control))
   else:
    tcp_reader,tcp_writer=await asyncio.wait_for(guest_accepted,35)
    async def guest_control(text):
     msg=parse_control(text)
     if msg=={'type':'host_playing'}:self.emit('playing');return
     if set(msg)=={'type','nonce'} and msg['type']=='peer_ping' and isinstance(msg['nonce'],str) and len(msg['nonce'])==16:
      await ws.send(canonical({'type':'peer_pong','nonce':msg['nonce']}));return
     if set(msg)=={'type','frame'} and msg['type']=='hash_challenge' and type(msg['frame']) is int and 0<=msg['frame']<=0xffffffff:
      result=await ipc_command('FRAME '+str(msg['frame']));parts=result.split()
      value=int(parts[2]) if len(parts)==3 and parts[0]=='FRAME' and int(parts[1])==msg['frame'] else None
      await ws.send(canonical({'type':'hash_reply','frame':msg['frame'],'hash':value}));return
     raise ValueError('Unexpected relay control')
    bridge_task=asyncio.create_task(forward(ws,tcp_reader,tcp_writer,guest_control))
    status=(await asyncio.wait_for(reader.readline(),45)).decode('ascii').strip()
    if status=='GUEST_TCP_CONNECTED':status=(await asyncio.wait_for(reader.readline(),45)).decode('ascii').strip()
    if status!='GUEST_READY':raise RuntimeError('Guest synchronization failed: '+status)
    await ws.send(canonical({'type':'guest_synced'}))
   if role=='host':
    while monitor_task is None and not bridge_task.done():await asyncio.sleep(.05)
    if monitor_task is not None:
     done,_=await asyncio.wait((bridge_task,monitor_task),return_when=asyncio.FIRST_COMPLETED)
     for task in done:task.result()
    else:await bridge_task
   else:await bridge_task
   raise ConnectionError('Online connection closed')
  finally:
   if 'path' in locals():path.unlink(missing_ok=True)
   if monitor_task and not monitor_task.done():monitor_task.cancel();await asyncio.gather(monitor_task,return_exceptions=True)
   if bridge_task and not bridge_task.done():bridge_task.cancel();await asyncio.gather(bridge_task,return_exceptions=True)
   if ipc_peer:
    try:ipc_peer[1].write(b'QUIT\n');await ipc_peer[1].drain();ipc_peer[1].close()
    except OSError:pass
   ipc.close();await ipc.wait_closed()
   if guest_server:guest_server.close();await guest_server.wait_closed()
   if self.session.process:
    try:await asyncio.to_thread(self.session.process.wait,10)
    except Exception:self.session.process.terminate();await asyncio.to_thread(self.session.process.wait,5)
    self.session.poll()
