import asyncio, unittest
from websockets.asyncio.server import serve
from app.phase13.client import RoomClient
from app.phase13.compatibility_v3 import PROTOCOL_V3
from app.phase13.protocol import IDENTITIES, HASH_FIELDS
from app.phase11.core import MatchConfiguration
from app.phase12.playbooks import LIBRARY_SHA
from services.phase13.server import RoomServer

APPROVED={'windows-x64':{('1'*64,'2'*64)},'macos-x64':{('3'*64,'4'*64)}}
APPROVED['__combinations__']={frozenset((('windows-x64','1'*64,'2'*64),('macos-x64','3'*64,'4'*64)))}
def ident(platform,exe,runtime):
 d={key:('a'*64 if key in HASH_FIELDS else 'same') for key in IDENTITIES}
 d.update(protocol_version=PROTOCOL_V3,platform=platform,emulator_sha256=exe,runtime_sha256=runtime)
 return d

class V3Rooms(unittest.IsolatedAsyncioTestCase):
 async def asyncSetUp(self):
  self.engine=RoomServer(v3_approved=APPROVED);self.server=await serve(self.engine.handler,'127.0.0.1',0,compression=None,max_size=65536)
  self.url='ws://127.0.0.1:'+str(self.server.sockets[0].getsockname()[1]);self.clients=[]
 async def asyncTearDown(self):
  for client in self.clients:await client.close()
  self.server.close();await self.server.wait_closed()
 async def until(self,client,pred):
  for _ in range(30):
   state=await asyncio.wait_for(client.receive(),3)
   if pred(state):return state
  self.fail('Expected room state not received')
 async def test_cross_platform_approved_identities_and_prepared_content(self):
  host=await RoomClient.host(self.url,True,protocol=PROTOCOL_V3,approved=APPROVED);self.clients.append(host)
  guest=await RoomClient.join(self.url,host.invite,True,protocol=PROTOCOL_V3,approved=APPROVED);self.clients.append(guest)
  a=ident('windows-x64','1'*64,'2'*64);b=ident('macos-x64','3'*64,'4'*64)
  await host.identity(a);await guest.identity(b)
  await host.selection('DEN',5);await guest.selection('JAX',5)
  await self.until(host,lambda s:s['verified'] and len(s['selections'])==2)
  await host.ready(True);await guest.ready(True)
  await self.until(host,lambda s:s['ready'].get('host') and s['ready'].get('guest'))
  config=MatchConfiguration(game_mode='online',player1_team='DEN',player2_team='JAX',player1_playbook=5,player2_playbook=5,prepared_rom_sha256='a'*64,playbook_library_sha256=LIBRARY_SHA,graphics_manifest_sha256='a'*64).canonical()
  x=dict(config,emulator_sha256=a['emulator_sha256'],online_identity=a);y=dict(config,emulator_sha256=b['emulator_sha256'],online_identity=b)
  await host.prepared(x);await guest.prepared(y)
  await self.until(host,lambda s:s['relay'])
  await self.until(guest,lambda s:s['relay'])
  await host.ws.send(b'frame');self.assertEqual(await asyncio.wait_for(guest.ws.recv(),3),b'frame')
 async def test_v2_and_v3_rooms_do_not_mix(self):
  host=await RoomClient.host(self.url,True,protocol=PROTOCOL_V3,approved=APPROVED);self.clients.append(host)
  with self.assertRaises(ValueError):await RoomClient.join(self.url,host.invite,True)
 async def test_changed_game_data_is_not_verified(self):
  host=await RoomClient.host(self.url,True,protocol=PROTOCOL_V3,approved=APPROVED);self.clients.append(host)
  guest=await RoomClient.join(self.url,host.invite,True,protocol=PROTOCOL_V3,approved=APPROVED);self.clients.append(guest)
  a=ident('windows-x64','1'*64,'2'*64);b=ident('macos-x64','3'*64,'4'*64);b['branding_sha256']='f'*64
  await host.identity(a);await guest.identity(b)
  state=await self.until(host,lambda s:'branding_sha256' in s['identity_mismatches'])
  self.assertFalse(state['verified']);self.assertFalse(state['relay'])
  with self.assertRaises(ValueError):await host.identity(dict(a,runtime_sha256='f'*64))
