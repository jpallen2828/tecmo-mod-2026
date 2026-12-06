import asyncio,json,unittest
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from services.phase13.server import RoomServer
from app.phase13.protocol import PROTOCOL,canonical
from app.phase13.compatibility_v3 import PROTOCOL_V3
from app.phase13.identity import online_identity
from app.phase11.core import MatchConfiguration
from app.phase12.playbooks import LIBRARY_SHA

class V3SocketTests(unittest.IsolatedAsyncioTestCase):
 async def asyncSetUp(self):
  self.a=('1'*64,'2'*64);self.b=('3'*64,'4'*64)
  self.policy={'windows-x64':{self.a},'macos-x64':{self.b},'__combinations__':{frozenset((('windows-x64',*self.a),('macos-x64',*self.b)))}}
  self.service=RoomServer(v3_approved=self.policy);self.server=await serve(self.service.handler,'127.0.0.1',0,compression=None,max_size=65536);self.url='ws://127.0.0.1:'+str(self.server.sockets[0].getsockname()[1]);self.peers=[]
 async def asyncTearDown(self):
  for p in self.peers:await p.close()
  self.server.close();await self.server.wait_closed()
 async def new(self):
  p=await connect(self.url,compression=None,max_size=65536);self.peers.append(p);return p
 async def send(self,p,**value):await p.send(canonical(value))
 async def wait(self,p,kind,predicate=lambda x:True):
  for i in range(30):
   raw=await asyncio.wait_for(p.recv(),3)
   if isinstance(raw,bytes):
    if kind=='binary':return raw
    continue
   x=json.loads(raw)
   if x['type']=='error':raise AssertionError(x)
   if x['type']==kind and predicate(x):return x
  self.fail('Missing '+kind)
 async def test_approved_distinct_builds_reach_relay_with_same_playbook(self):
  host=await self.new();await self.send(host,type='create',protocol=PROTOCOL_V3);code=(await self.wait(host,'created'))['invite']
  wrong=await self.new();await self.send(wrong,type='join',protocol=PROTOCOL,invite=code);self.assertEqual(json.loads(await asyncio.wait_for(wrong.recv(),3))['type'],'error')
  guest=await self.new();await self.send(guest,type='join',protocol=PROTOCOL_V3,invite=code);await self.wait(guest,'joined')
  identities=[]
  for platform,pair in (('windows-x64',self.a),('macos-x64',self.b)):
   x=online_identity('a'*64,b'startup',pair[0]);x.update(protocol_version=PROTOCOL_V3,platform=platform,runtime_sha256=pair[1]);identities.append(x)
  for p,x in zip((host,guest),identities):await self.send(p,type='identity',identity=x)
  await self.send(host,type='selection',team='DEN',playbook=5);await self.send(guest,type='selection',team='JAX',playbook=5)
  await self.wait(host,'state',lambda s:s['verified'] and len(s['selections'])==2)
  for p in (host,guest):await self.send(p,type='ready',ready=True)
  await self.wait(host,'state',lambda s:s['ready'].get('host') and s['ready'].get('guest'))
  for p,x in zip((host,guest),identities):
   cfg=MatchConfiguration(game_mode='online',player1_team='DEN',player2_team='JAX',player1_playbook=5,player2_playbook=5,prepared_rom_sha256='b'*64,graphics_manifest_sha256='a'*64,playbook_library_sha256=LIBRARY_SHA,emulator_sha256=x['emulator_sha256']).canonical();cfg['online_identity']=x
   await self.send(p,type='prepared',configuration=cfg)
  await self.wait(host,'state',lambda s:s['relay']);await self.wait(guest,'state',lambda s:s['relay'])
  await host.send(b'v3-real-socket');self.assertEqual(await self.wait(guest,'binary'),b'v3-real-socket')
 async def test_distinct_runtimes_without_reviewed_pair_cannot_ready(self):
  self.policy['__combinations__'].clear();host=await self.new();await self.send(host,type='create',protocol=PROTOCOL_V3);code=(await self.wait(host,'created'))['invite'];guest=await self.new();await self.send(guest,type='join',protocol=PROTOCOL_V3,invite=code);await self.wait(guest,'joined')
  for p,platform,pair in ((host,'windows-x64',self.a),(guest,'macos-x64',self.b)):
   x=online_identity('a'*64,b'startup',pair[0]);x.update(protocol_version=PROTOCOL_V3,platform=platform,runtime_sha256=pair[1]);await self.send(p,type='identity',identity=x)
  state=await self.wait(host,'state',lambda s:'emulator_build_combination' in s['identity_mismatches']);self.assertFalse(state['verified'])
