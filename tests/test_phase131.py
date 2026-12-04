import unittest,asyncio,ssl
from unittest.mock import patch
from app.phase13.protocol import friend_code,validate_token,PROTOCOL,FRIEND_ALPHABET
from app.phase13.bridge import connect_retry,validate_endpoint,validate_production_endpoint
from services.phase13.server import RoomServer
class Codes(unittest.TestCase):
 def test_friend_codes_normalize_and_are_unique(self):
  codes={friend_code() for _ in range(10000)};self.assertEqual(len(codes),10000);self.assertEqual(len(FRIEND_ALPHABET),32)
  for code in list(codes)[:20]:self.assertEqual(validate_token(code.lower().replace('-', ' ')),code)
  for invalid in ('A'*32,'1'*16,'A'*15,'A'*16+'!',None):
   with self.assertRaises(ValueError):validate_token(invalid)
 def test_protocol_v2_and_production_endpoint(self):
  self.assertEqual(PROTOCOL,'tecmo-online-v2');self.assertEqual(validate_endpoint('wss://rooms.example.org/'),'wss://rooms.example.org/')
  for x in ('ws://127.0.0.1:1','wss://u:p@example.org','https://example.org'):
   with self.assertRaises(ValueError):validate_endpoint(x)
  for x in ('wss://localhost','wss://127.0.0.1','wss://example.org/?secret=1'):
   with self.assertRaises(ValueError):validate_production_endpoint(x)
  self.assertEqual(validate_production_endpoint('wss://rooms.example.org/'),'wss://rooms.example.org/')
 def test_public_rate_limits_include_creation(self):
  service=RoomServer()
  for i in range(20):service.rate_limit('192.0.2.1')
  with self.assertRaises(ValueError):service.rate_limit('192.0.2.1')
  service.rate_limit('192.0.2.2')
 def test_managed_proxy_requires_sanitized_header_and_private_ingress(self):
  class Headers:
   def __init__(self,v):self.v=v
   def get_all(self,k):return self.v
  class W:
   remote_address=('10.0.0.1',10)
   request=type('R',(),{'headers':Headers(['198.51.100.1'])})()
  svc=RoomServer(managed_proxy=True);self.assertEqual(svc.client_address(W()),'198.51.100.1')
  w=W();w.remote_address=('8.8.8.8',10)
  with self.assertRaises(ValueError):svc.client_address(w)
  w=W();w.request=type('R',(),{'headers':Headers([])})()
  with self.assertRaises(ValueError):svc.client_address(w)
class ManagedProxy(unittest.IsolatedAsyncioTestCase):
 async def test_managed_ingress_requires_one_cloudflare_client_address(self):
  import json
  from websockets.asyncio.server import serve
  from websockets.asyncio.client import connect
  from app.phase13.protocol import canonical
  engine=RoomServer(managed_proxy=True)
  async with serve(engine.handler,'127.0.0.1',0) as server:
   url='ws://127.0.0.1:'+str(server.sockets[0].getsockname()[1])
   async with connect(url,additional_headers={'CF-Connecting-IP':'198.51.100.7','X-Forwarded-For':'203.0.113.1'}) as ws:
    await ws.send(canonical({'type':'create','protocol':PROTOCOL}))
    self.assertEqual(json.loads(await ws.recv())['type'],'created')
    self.assertIn('198.51.100.7',engine.attempts)
    self.assertNotIn('203.0.113.1',engine.attempts)
   async with connect(url) as ws:
    self.assertEqual(json.loads(await ws.recv())['type'],'error')
class Retry(unittest.IsolatedAsyncioTestCase):
 async def test_retries_then_succeeds(self):
  calls=[];sentinel=object()
  async def fake(*args):
   calls.append(1)
   if len(calls)<3:raise OSError('cold')
   return sentinel
  async def sleep(*args):pass
  with patch('app.phase13.bridge.open_room',fake),patch('app.phase13.bridge.asyncio.sleep',sleep):
   msgs=[];self.assertIs(await connect_retry('wss://example.org',on_retry=msgs.append),sentinel);self.assertEqual(len(msgs),2)
 async def test_tls_failures_are_not_retried(self):
  async def bad(*args):raise ssl.SSLError('bad certificate')
  with patch('app.phase13.bridge.open_room',bad):
   with self.assertRaises(ssl.SSLError):await connect_retry('wss://example.org')
 async def test_cancel_is_prompt(self):
  async def bad(*args):raise OSError('down')
  with patch('app.phase13.bridge.open_room',bad):
   task=asyncio.create_task(connect_retry('wss://example.org'));await asyncio.sleep(.01);task.cancel()
   with self.assertRaises(asyncio.CancelledError):await task
class LiveService(unittest.IsolatedAsyncioTestCase):
 async def asyncSetUp(self):
  from websockets.asyncio.server import serve
  self.engine=RoomServer();self.server=await serve(self.engine.handler,'127.0.0.1',0,max_size=65536,max_queue=8,compression=None)
  self.url='ws://127.0.0.1:'+str(self.server.sockets[0].getsockname()[1]);self.clients=[]
 async def asyncTearDown(self):
  for c in self.clients:await c.close()
  self.server.close();await self.server.wait_closed()
 async def new(self):
  from websockets.asyncio.client import connect
  c=await connect(self.url);self.clients.append(c);return c
 async def test_actual_room_with_normalized_code_and_old_client_rejection(self):
  from app.phase13.client import RoomClient
  host=await RoomClient.host(self.url,True);self.clients.append(host.ws)
  guest=await RoomClient.join(self.url,host.invite.lower().replace('-',' '),True);self.clients.append(guest.ws)
  self.assertEqual(guest.invite,host.invite)
  old=await self.new();await old.send('{"type":"create","protocol":"tecmo-online-v1"}')
  import json
  self.assertEqual(json.loads(await old.recv())['type'],'error')
 async def test_connection_limit_and_cleanup(self):
  import json
  from app.phase13.protocol import canonical
  peers=[]
  for i in range(4):
   w=await self.new();await w.send(canonical({'type':'create','protocol':PROTOCOL}));self.assertEqual(json.loads(await w.recv())['type'],'created');peers.append(w)
  fifth=await self.new()
  self.assertEqual(json.loads(await fifth.recv())['type'],'error')
  await peers[0].close()
  for _ in range(30):
   if self.engine.active==3:break
   await asyncio.sleep(.01)
  self.assertEqual(self.engine.active,3);self.assertEqual(len(self.engine.rooms),3)
if __name__=='__main__':unittest.main()
