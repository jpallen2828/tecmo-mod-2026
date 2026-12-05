import asyncio,json,sys,unittest,tempfile,ssl,subprocess,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from services.phase13.server import RoomServer
from app.phase13.protocol import PROTOCOL,canonical
from app.phase13.identity import online_identity
from app.phase13.bridge import validate_endpoint,guest_listener,host_bridge,forward,open_room
from app.phase11.core import MatchConfiguration
from app.phase12.playbooks import LIBRARY_SHA
from app.phase12.startup import local_startup

class RoomTests(unittest.IsolatedAsyncioTestCase):
 async def asyncSetUp(self):
  self.engine=RoomServer();self.server=await serve(self.engine.handler,'127.0.0.1',0,compression=None,max_size=65536)
  self.url='ws://127.0.0.1:'+str(self.server.sockets[0].getsockname()[1]);self.peers=[]
 async def asyncTearDown(self):
  for ws in self.peers:await ws.close()
  self.server.close();await self.server.wait_closed()
 async def new(self):
  ws=await connect(self.url,compression=None,max_size=65536);self.peers.append(ws);return ws
 async def send(self,ws,**message):await ws.send(canonical(message))
 async def wait(self,ws,kind):
  for _ in range(16):
   item=await asyncio.wait_for(ws.recv(),3)
   if isinstance(item,bytes):return item
   obj=json.loads(item)
   if obj['type']==kind:return obj
  self.fail('Expected event not received')
 async def pair(self):
  host=await self.new();await self.send(host,type='create',protocol=PROTOCOL);created=await self.wait(host,'created')
  guest=await self.new();await self.send(guest,type='join',protocol=PROTOCOL,invite=created['invite']);await self.wait(guest,'joined')
  return host,guest,created['invite']
 async def test_room_lobby_and_stream(self):
  host,guest,code=await self.pair();third=await self.new();await self.send(third,type='join',protocol=PROTOCOL,invite=code)
  self.assertEqual((await self.wait(third,'error'))['message'],'Room unavailable')
  identity=online_identity('a'*64,local_startup('DEN','JAX').encode())
  for ws in (host,guest):await self.send(ws,type='identity',identity=identity)
  await self.send(host,type='selection',team='DEN',playbook=3);await self.send(guest,type='selection',team='JAX',playbook=5)
  # Wait for each echo so independent peers cannot race readiness against selections.
  while True:
   state=await self.wait(host,'state')
   if len(state['selections'])==2 and state['verified']:break
  await self.send(host,type='ready',ready=True);await self.send(guest,type='ready',ready=True)
  while True:
   state=await self.wait(host,'state')
   if state['ready'].get('host') and state['ready'].get('guest'):break
  config=MatchConfiguration(game_mode='online',player1_team='DEN',player2_team='JAX',player1_playbook=3,player2_playbook=5,prepared_rom_sha256='b'*64,graphics_manifest_sha256='a'*64,playbook_library_sha256=LIBRARY_SHA).canonical();config['online_identity']=identity
  for ws in (host,guest):await self.send(ws,type='prepared',configuration=config)
  while not (await self.wait(host,'state'))['relay']:pass
  while not (await self.wait(guest,'state'))['relay']:pass
  async def echo(reader,writer):
   try:
    while data:=await reader.read(32768):writer.write(data);await writer.drain()
   finally:writer.close();await writer.wait_closed()
  target=await asyncio.start_server(echo,'127.0.0.1',0);server,accepted,port=await guest_listener()
  try:
   upload=asyncio.create_task(host_bridge(host,target.sockets[0].getsockname()[1]))
   reader,writer=await asyncio.open_connection('127.0.0.1',port);r,w=await asyncio.wait_for(accepted,3)
   download=asyncio.create_task(forward(guest,r,w))
   payload=bytes(range(256))*4096;writer.write(payload);await writer.drain()
   self.assertEqual(await asyncio.wait_for(reader.readexactly(len(payload)),10),payload)
   writer.close();await writer.wait_closed()
   await asyncio.wait_for(asyncio.gather(upload,download,return_exceptions=True),5)
  finally:
   target.close();server.close();await target.wait_closed();await server.wait_closed()
 async def test_tls_requires_trusted_certificate(self):
  openssl=Path('C:/Program Files/Git/usr/bin/openssl.exe')
  if not openssl.exists() and shutil.which('openssl'):openssl=Path(shutil.which('openssl'))
  if not openssl.exists():self.skipTest('OpenSSL is unavailable')
  with tempfile.TemporaryDirectory(prefix='tecmo-tls-') as t:
   cert=Path(t)/'cert.pem';key=Path(t)/'key.pem'
   config=Path(t)/'openssl.cnf';config.write_text('[req]\ndistinguished_name=dn\nx509_extensions=ext\n[dn]\n[ext]\nsubjectAltName=DNS:localhost,IP:127.0.0.1\n')
   subprocess.run([str(openssl),'req','-x509','-newkey','rsa:2048','-nodes','-keyout',str(key),'-out',str(cert),'-days','1','-subj','/CN=localhost','-config',str(config)],check=True,capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
   context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.load_cert_chain(cert,key)
   listener=await serve(self.engine.handler,'127.0.0.1',0,ssl=context,compression=None)
   uri='wss://127.0.0.1:'+str(listener.sockets[0].getsockname()[1])
   try:
    with self.assertRaises((ssl.SSLError,OSError)):await open_room(uri)
    trusted=ssl.create_default_context(cafile=str(cert));ws=await open_room(uri,ssl_context=trusted)
    try:
     await self.send(ws,type='create',protocol=PROTOCOL);self.assertEqual((await self.wait(ws,'created'))['role'],'host')
    finally:await ws.close()
   finally:listener.close();await listener.wait_closed()
 async def test_mismatched_identity_and_expired_invite(self):
  host,guest,_=await self.pair();one=online_identity('a'*64,local_startup('DEN','JAX').encode());two=dict(one);two['emulator_sha256']='f'*64
  await self.send(host,type='identity',identity=one);await self.send(guest,type='identity',identity=two)
  while True:
   status=await self.wait(host,'state')
   if status['identity_mismatches']:break
  self.assertEqual(status['identity_mismatches'],['emulator_sha256']);self.assertFalse(status['verified'])
  extra=await self.new();await self.send(extra,type='create',protocol=PROTOCOL);created=await self.wait(extra,'created')
  self.engine.rooms[created['invite']].created-=1000
  late=await self.new();await self.send(late,type='join',protocol=PROTOCOL,invite=created['invite']);self.assertEqual((await self.wait(late,'error'))['message'],'Room unavailable')
 async def test_loopback_bridge_listener_and_endpoint_policy(self):
  self.assertEqual(validate_endpoint('wss://relay.example.test/room'),'wss://relay.example.test/room')
  with self.assertRaises(ValueError):validate_endpoint('ws://example.test/',True)
  with self.assertRaises(ValueError):validate_endpoint('ws://127.0.0.1/')
  self.assertEqual(validate_endpoint('ws://127.0.0.1/',True),'ws://127.0.0.1/')
  server,accepted,port=await guest_listener()
  try:
   reader,writer=await asyncio.open_connection('127.0.0.1',port);peer,peer_writer=await asyncio.wait_for(accepted,3)
   writer.write(b'local data');await writer.drain();self.assertEqual(await peer.readexactly(10),b'local data')
   writer.close();peer_writer.close();await writer.wait_closed();await peer_writer.wait_closed()
  finally:server.close();await server.wait_closed()
 async def test_invalid_and_duplicate_selections(self):
  bad=await self.new();await self.send(bad,type='join',protocol=PROTOCOL,invite='A'*32);self.assertEqual((await self.wait(bad,'error'))['message'],'Invalid friend code')
  host,guest,_=await self.pair();await self.send(host,type='selection',team='BUF',playbook=5)
  while 'host' not in (await self.wait(guest,'state'))['selections']:pass
  await self.send(guest,type='selection',team='BUF',playbook=3)
  self.assertEqual((await self.wait(guest,'selection_rejected'))['message'],'The other player already selected that team.')
  await self.send(guest,type='selection',team='JAX',playbook=3)
  while (await self.wait(guest,'state'))['selections'].get('guest',{}).get('team')!='JAX':pass
 async def test_change_invalidates_readiness(self):
  host,guest,_=await self.pair();identity=online_identity('a'*64,local_startup('DEN','JAX').encode())
  for ws in (host,guest):await self.send(ws,type='identity',identity=identity)
  await self.send(host,type='selection',team='DEN',playbook=3);await self.send(guest,type='selection',team='JAX',playbook=5)
  while True:
   state=await self.wait(host,'state')
   if len(state['selections'])==2 and state['verified']:break
  await self.send(host,type='ready',ready=True)
  while not (await self.wait(guest,'state'))['ready'].get('host'):pass
  await self.send(guest,type='selection',team='JAX',playbook=2)
  while True:
   state=await self.wait(host,'state')
   if state['selections'].get('guest',{}).get('playbook')==2:break
  self.assertEqual(state['ready'],{})
if __name__=='__main__':unittest.main()
