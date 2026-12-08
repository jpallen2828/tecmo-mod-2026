"""Private two-peer room coordinator and ordered binary relay.

Development only until native emulator hardening and end-to-end validation pass.
"""
from __future__ import annotations
import argparse,asyncio,ipaddress,json,os,random,signal,ssl,time
from dataclasses import dataclass,field
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed
from app.phase13.protocol import PROTOCOL,MAX_MESSAGE,parse_control,validate_identity,validate_selection,validate_token,friend_code,canonical
from app.phase13.compatibility_v3 import PLATFORMS,PROTOCOL_V3,validate_v3,compatible_v3,compatible_configurations_v3
ROOM_TTL=600; IDLE_TIMEOUT=300; MAX_ROOMS=32; MAX_CONNECTIONS=96; MAX_PER_ADDRESS=4

@dataclass
class Room:
 code:str
 host:object
 protocol:str=PROTOCOL
 created:float=field(default_factory=time.monotonic)
 guest:object=None
 selections:dict=field(default_factory=dict)
 identities:dict=field(default_factory=dict)
 ready:dict=field(default_factory=dict)
 prepared:dict=field(default_factory=dict)
 relay:bool=False
 guest_synced:bool=False
 host_playing:bool=False
 hash_challenge:int|None=None
 last_challenge:float=0
 ping_nonce:str|None=None
 last_ping:float=0
 delay_queues:dict=field(default_factory=dict)
 delay_tasks:list=field(default_factory=list)
 last_due:dict=field(default_factory=dict)
 lock:asyncio.Lock=field(default_factory=asyncio.Lock)

class RoomServer:
 def __init__(self,transport_delay=0,transport_jitter=0,managed_proxy=False,v3_approved=None,local_host_only=False):self.rooms={};self.attempts={};self.connections={};self.active=0;self.managed_proxy=managed_proxy;self.local_host_only=local_host_only;self.lock=asyncio.Lock();self.transport_delay=transport_delay;self.transport_jitter=transport_jitter;self.random=random.Random(0);self.v3_approved=v3_approved or {}
 async def send(self,ws,obj):await asyncio.wait_for(ws.send(canonical(obj)),5)
 def state(self,room):
  both=len(room.identities)==2
  excluded={'platform','emulator_sha256','runtime_sha256'} if room.protocol==PROTOCOL_V3 else set()
  mismatches=([k for k in room.identities['host'] if k not in excluded and room.identities['host'][k]!=room.identities['guest'][k]] if both else [])
  verified=both and (compatible_v3(room.identities['host'],room.identities['guest'],self.v3_approved) if room.protocol==PROTOCOL_V3 else room.identities['host']==room.identities['guest'])
  if both and room.protocol==PROTOCOL_V3 and not verified and not mismatches:mismatches=['emulator_build_combination']
  return {'type':'state','connected':{'host':room.host is not None,'guest':room.guest is not None},'selections':room.selections.copy(),'ready':room.ready.copy(),'verified':verified,'identity_mismatches':mismatches,'relay':room.relay}
 async def broadcast(self,room,obj):
  for ws in (room.host,room.guest):
   if ws is not None:await self.send(ws,obj)
 def client_address(self,ws):
  peer=ws.remote_address
  if not peer:raise ValueError('Missing peer address')
  if not self.managed_proxy:return str(ipaddress.ip_address(peer[0]))
  # Render routes through its private ingress and documents that its Cloudflare
  # edge overwrites CF-Connecting-IP. Never accept this header in direct mode.
  if not ipaddress.ip_address(peer[0]).is_private:raise ValueError('Untrusted proxy')
  values=ws.request.headers.get_all('CF-Connecting-IP')
  if len(values)!=1:raise ValueError('Missing trusted client address')
  return str(ipaddress.ip_address(values[0]))
 def rate_limit(self,key):
  now=time.monotonic()
  self.attempts={k:[t for t in v if now-t<60] for k,v in self.attempts.items() if any(now-t<60 for t in v)}
  if key not in self.attempts and len(self.attempts)>=4096:raise ValueError('Room service is busy')
  values=self.attempts.setdefault(key,[])
  if len(values)>=20:raise ValueError('Too many room attempts. Try again later.')
  values.append(now)
 async def handler(self,ws):
  room=None;role=None;key=None;counted=False
  try:
   key=self.client_address(ws)
   async with self.lock:
    if self.active>=MAX_CONNECTIONS or self.connections.get(key,0)>=MAX_PER_ADDRESS:raise ValueError('Room service is busy')
    self.rate_limit(key);self.active+=1;self.connections[key]=self.connections.get(key,0)+1;counted=True
   request=parse_control(await asyncio.wait_for(ws.recv(),10))
   valid_protocols={PROTOCOL}|({PROTOCOL_V3} if self.v3_approved else set())
   if set(request)=={'type','protocol'} and request['type']=='create' and isinstance(request['protocol'],str) and request['protocol'] in valid_protocols:
    if self.local_host_only and not ipaddress.ip_address(ws.remote_address[0]).is_loopback:raise ValueError('Only the local host can create a LAN room')
    async with self.lock:
     if len(self.rooms)>=MAX_ROOMS:raise ValueError('Room service is at capacity')
     code=friend_code()
     while code in self.rooms:code=friend_code()
     room=Room(code,ws,protocol=request['protocol']);self.rooms[code]=room;role='host'
    await self.send(ws,{'type':'created','invite':code,'role':'host','protocol':room.protocol})
   elif set(request)=={'type','protocol','invite'} and request['type']=='join' and isinstance(request['protocol'],str) and request['protocol'] in valid_protocols:
    code=validate_token(request['invite'])
    async with self.lock:
     room=self.rooms.get(code)
     if room is None or room.protocol!=request['protocol'] or time.monotonic()-room.created>ROOM_TTL or room.guest is not None:raise ValueError('Room unavailable')
     room.guest=ws;role='guest'
    await self.send(ws,{'type':'joined','role':'guest','protocol':room.protocol})
    async with room.lock:await self.broadcast(room,self.state(room))
   else:raise ValueError('Invalid room request')
   while True:
    packet=await asyncio.wait_for(ws.recv(),IDLE_TIMEOUT)
    async with room.lock:
     if isinstance(packet,bytes):
      if not room.relay or not packet or len(packet)>MAX_MESSAGE:raise ValueError('Invalid relay data')
      peer=room.guest if role=='host' else room.host
      if peer is None:raise ValueError('Opponent disconnected')
      if self.transport_delay:
       if role not in room.delay_queues:
        queue=asyncio.Queue(maxsize=32);room.delay_queues[role]=queue
        async def pump(q,destination):
         while True:
          due,data=await q.get();await asyncio.sleep(max(0,due-asyncio.get_running_loop().time()));await destination.send(data)
        room.delay_tasks.append(asyncio.create_task(pump(queue,peer)))
       delay=max(0,self.transport_delay+self.random.uniform(-self.transport_jitter,self.transport_jitter))
       due=max(asyncio.get_running_loop().time()+delay,room.last_due.get(role,0));room.last_due[role]=due
       await room.delay_queues[role].put((due,packet))
      else:await asyncio.wait_for(peer.send(packet),5)
      continue
     msg=parse_control(packet);kind=msg['type']
     if room.relay:
      if msg=={'type':'guest_synced'} and role=='guest' and not room.guest_synced:
       room.guest_synced=True;await self.send(room.host,{'type':'guest_synced'});continue
      if msg=={'type':'host_playing'} and role=='host' and room.guest_synced and not room.host_playing:
       room.host_playing=True;await self.send(room.guest,{'type':'host_playing'});continue
      if room.host_playing and role=='host' and set(msg)=={'type','nonce'} and msg['type']=='peer_ping' and isinstance(msg['nonce'],str) and len(msg['nonce'])==16 and all(c in '0123456789abcdef' for c in msg['nonce']):
       if room.ping_nonce is not None or time.monotonic()-room.last_ping<2:raise ValueError('Invalid ping rate')
       room.ping_nonce=msg['nonce'];room.last_ping=time.monotonic();await self.send(room.guest,msg);continue
      if room.host_playing and role=='guest' and set(msg)=={'type','nonce'} and msg['type']=='peer_pong' and msg['nonce']==room.ping_nonce and room.ping_nonce is not None:
       room.ping_nonce=None;await self.send(room.host,msg);continue
      if room.host_playing and role=='host' and set(msg)=={'type','frame'} and msg['type']=='hash_challenge' and type(msg['frame']) is int and 0<=msg['frame']<=0xffffffff:
       if room.hash_challenge is not None or time.monotonic()-room.last_challenge<2:raise ValueError('Invalid state-check rate')
       room.hash_challenge=msg['frame'];room.last_challenge=time.monotonic();await self.send(room.guest,msg);continue
      if room.host_playing and role=='guest' and set(msg)=={'type','frame','hash'} and msg['type']=='hash_reply' and msg['frame']==room.hash_challenge and (msg['hash'] is None or (type(msg['hash']) is int and 0<=msg['hash']<=0xffffffffffffffff)):
       room.hash_challenge=None;await self.send(room.host,msg);continue
      raise ValueError('Match is already locked')
     if kind=='identity' and set(msg)=={'type','identity'}:
      room.identities[role]=validate_v3(msg['identity'],self.v3_approved) if room.protocol==PROTOCOL_V3 else validate_identity(msg['identity']);room.ready.clear();room.prepared.clear()
     elif kind=='selection' and set(msg)=={'type','team','playbook'}:
      choice=validate_selection(msg['team'],msg['playbook']);other='guest' if role=='host' else 'host'
      if room.selections.get(other,{}).get('team')==choice['team']:
       await self.send(ws,{'type':'selection_rejected','message':'The other player already selected that team.'});continue
      room.selections[role]=choice;room.ready.clear();room.prepared.clear()
     elif kind=='ready' and set(msg)=={'type','ready'} and type(msg['ready']) is bool:
      if msg['ready'] and (len(room.selections)!=2 or not self.state(room)['verified']):raise ValueError('Selections or compatibility are incomplete')
      room.ready[role]=msg['ready'];room.prepared.clear()
     elif kind=='prepared' and set(msg)=={'type','configuration'}:
      config=msg['configuration']
      if not all(room.ready.get(r) is True for r in ('host','guest')):raise ValueError('Players are not ready')
      if not isinstance(config,dict) or len(canonical(config))>MAX_MESSAGE:raise ValueError('Invalid match configuration')
      # Never process paths, commands, scripts, or patch directives from peers.
      required={'schema','mode','participants','cpu_participant','roster_projection','base_sha256','branding_sha256','prepared_rom_sha256','playbook_library_sha256','game_version','emulator_version','emulator_sha256','graphics_manifest_sha256','gameplay_settings','online_identity'}
      if set(config)!=required or config.get('mode')!='online':raise ValueError('Unexpected match configuration fields')
      if config.get('participants')!=[{'team':room.selections['host']['team'],'playbook':room.selections['host']['playbook'],'controller':1},{'team':room.selections['guest']['team'],'playbook':room.selections['guest']['playbook'],'controller':2}]:raise ValueError('Prepared selections differ')
      if config.get('online_identity')!=room.identities[role]:raise ValueError('Prepared identity differs')
      room.prepared[role]=config
      if len(room.prepared)==2:
       equal=compatible_configurations_v3(room.prepared['host'],room.prepared['guest'],self.v3_approved) if room.protocol==PROTOCOL_V3 else room.prepared['host']==room.prepared['guest']
       if not equal:raise ValueError('Prepared match identities differ')
       room.relay=True
     else:raise ValueError('Invalid message')
     await self.broadcast(room,self.state(room))
  except (ValueError,asyncio.TimeoutError,ConnectionClosed) as exc:
   if not isinstance(exc,ConnectionClosed):
    try:await self.send(ws,{'type':'error','message':str(exc)})
    except ConnectionClosed:pass
  finally:
   if counted:
    async with self.lock:
     self.active-=1;self.connections[key]-=1
     if not self.connections[key]:del self.connections[key]
   if room is not None and role is not None:
    async with self.lock:self.rooms.pop(room.code,None)
    for task in room.delay_tasks:task.cancel()
    await asyncio.gather(*room.delay_tasks,return_exceptions=True)
    peer=room.guest if role=='host' else room.host
    if peer is not None:
     try:await self.send(peer,{'type':'closed','reason':'Opponent disconnected or room closed'});await peer.close()
     except ConnectionClosed:pass

def read_v3_allowlist(path):
 with open(path,encoding='utf8') as f:data=json.load(f)
 combinations=[]
 if isinstance(data,dict) and 'runtimes' in data:
  if set(data)!={'runtimes','combinations'} or not isinstance(data['combinations'],list):raise ValueError('Invalid v3 compatibility policy')
  combinations=data['combinations'];data=data['runtimes']
 if not isinstance(data,dict) or not data or set(data)-PLATFORMS:raise ValueError('Invalid v3 platform allowlist')
 result={}
 for platform,pairs in data.items():
  if not isinstance(pairs,list) or not pairs:raise ValueError('Empty v3 platform allowlist')
  result[platform]=set()
  for pair in pairs:
   if not isinstance(pair,list) or len(pair)!=2 or any(not isinstance(h,str) or len(h)!=64 or any(c not in '0123456789abcdef' for c in h) for h in pair):raise ValueError('Invalid v3 runtime pair')
   result[platform].add(tuple(pair))
 reviewed=set()
 for combination in combinations:
  if not isinstance(combination,list) or len(combination)!=2:raise ValueError('Invalid v3 combination')
  builds=[]
  for build in combination:
   if not isinstance(build,list) or len(build)!=3 or not isinstance(build[0],str) or build[0] not in result or tuple(build[1:]) not in result[build[0]]:raise ValueError('Unapproved runtime in v3 combination')
   builds.append(tuple(build))
  if builds[0]==builds[1]:raise ValueError('Identical runtime combination is redundant')
  reviewed.add(frozenset(builds))
 if reviewed:result['__combinations__']=reviewed
 return result

def resolve_v3_policy(path=None,use_builtins=False):
 if path and use_builtins:raise ValueError('Choose either an allowlist file or the built-in policy')
 if path:return read_v3_allowlist(path)
 if use_builtins:
  from app.phase13.compatibility_v3 import APPROVED_RUNTIMES
  return APPROVED_RUNTIMES
 return None

async def main():
 p=argparse.ArgumentParser();p.add_argument('--host',default='127.0.0.1');p.add_argument('--port',type=int,default=8765);p.add_argument('--cert');p.add_argument('--key');p.add_argument('--local-insecure',action='store_true');p.add_argument('--render-proxy',action='store_true');p.add_argument('--v3-allowlist');p.add_argument('--v3-approved-builtins',action='store_true',help='Enable only the reviewed built-in v3 compatibility policy');a=p.parse_args()
 if a.render_proxy:
  if a.local_insecure or a.cert or a.key or os.environ.get('RENDER')!='true':raise SystemExit('Managed proxy mode requires the Render environment and no direct TLS flags')
  a.host='0.0.0.0';a.port=int(os.environ['PORT']);context=None
 elif a.local_insecure:
  if a.host not in ('127.0.0.1','::1','localhost'):raise SystemExit('Insecure mode is restricted to loopback')
  context=None
 else:
  if not a.cert or not a.key:raise SystemExit('TLS certificate and key are required')
  context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.minimum_version=ssl.TLSVersion.TLSv1_2;context.load_cert_chain(a.cert,a.key)
 server=RoomServer(managed_proxy=a.render_proxy,v3_approved=resolve_v3_policy(a.v3_allowlist,a.v3_approved_builtins))
 def health(connection,request):
  if request.path=='/health':return connection.respond(200,'ok\n')
  if request.path!='/':return connection.respond(404,'Not found\n')
 async with serve(server.handler,a.host,a.port,ssl=context,process_request=health,max_size=MAX_MESSAGE,max_queue=8,write_limit=65536,compression=None,ping_interval=20,ping_timeout=20,open_timeout=10,close_timeout=5):
  print(f'Private room service listening on {a.host}:{a.port}',flush=True)
  stop=asyncio.Event();loop=asyncio.get_running_loop()
  try:loop.add_signal_handler(signal.SIGTERM,stop.set)
  except (NotImplementedError,RuntimeError):pass
  await stop.wait()
if __name__=='__main__':asyncio.run(main())
