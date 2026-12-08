"""Local-only TCP endpoints for authenticated room relay traffic."""
from __future__ import annotations
import asyncio,ipaddress,ssl,time
from urllib.parse import urlsplit
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus
from .protocol import MAX_MESSAGE

def validate_endpoint(url,allow_local_insecure=False):
 parsed=urlsplit(url)
 if parsed.scheme not in ('wss','ws') or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:raise ValueError('Invalid room-service endpoint')
 if parsed.scheme=='ws':
  if not allow_local_insecure:raise ValueError('TLS is required for room service')
  try:local=ipaddress.ip_address(parsed.hostname).is_loopback
  except ValueError:local=parsed.hostname.lower()=='localhost'
  if not local:raise ValueError('Insecure service must be loopback only')
 return url

def validate_production_endpoint(url):
 validate_endpoint(url)
 parsed=urlsplit(url);host=parsed.hostname.lower()
 if host=='localhost' or host.endswith('.localhost') or host.endswith('.local'):raise ValueError('Production service must use a public DNS name')
 try:ipaddress.ip_address(host)
 except ValueError:pass
 else:raise ValueError('Production service must use a stable public DNS name')
 if '.' not in host or parsed.query:raise ValueError('Invalid production service endpoint')
 return url

def open_room(url,allow_local_insecure=False,ssl_context=None,no_proxy=False):
 validate_endpoint(url,allow_local_insecure)
 options={'compression':None,'max_size':MAX_MESSAGE,'max_queue':8,'write_limit':65536,'ping_interval':20,'ping_timeout':20,'open_timeout':10,'close_timeout':5}
 if ssl_context is not None:options['ssl']=ssl_context
 if no_proxy:options['proxy']=None
 return connect(url,**options)

async def connect_retry(url,allow_local_insecure=False,ssl_context=None,on_retry=None,deadline_seconds=110,no_proxy=False):
 validate_endpoint(url,allow_local_insecure)
 deadline=time.monotonic()+deadline_seconds;attempt=0
 while True:
  try:return await (open_room(url,allow_local_insecure,ssl_context,no_proxy=True) if no_proxy else open_room(url,allow_local_insecure,ssl_context))
  except ssl.SSLError:raise
  except InvalidStatus as exc:
   if exc.response.status_code not in (502,503,504):raise
  except (OSError,TimeoutError):pass
  if time.monotonic()>=deadline:raise ConnectionError('Online service is temporarily unavailable. Please try again.')
  attempt+=1
  if on_retry:on_retry('Starting online service...')
  await asyncio.sleep(min(2+attempt,8,max(0,deadline-time.monotonic())))

async def forward(ws,reader,writer,on_control=None,metrics=None):
 """Relay raw bytes without assuming TCP and WebSocket record boundaries match."""
 async def upload():
  while data:=await reader.read(MAX_MESSAGE):
   if metrics is not None:metrics['upload_bytes']=metrics.get('upload_bytes',0)+len(data)
   await ws.send(data)
 async def download():
  async for data in ws:
   if isinstance(data,str):
    if on_control is None:raise ValueError('Unexpected room relay message')
    await on_control(data);continue
   if not data:raise ValueError('Unexpected room relay message')
   if metrics is not None:metrics['download_bytes']=metrics.get('download_bytes',0)+len(data)
   writer.write(data);await writer.drain()
 tasks=[asyncio.create_task(upload()),asyncio.create_task(download())]
 try:
  done,pending=await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
  for task in pending:task.cancel()
  await asyncio.gather(*pending,return_exceptions=True)
  for task in done:task.result()
 finally:
  for task in tasks:
   if not task.done():task.cancel()
  await asyncio.gather(*tasks,return_exceptions=True)
  writer.close()
  try:await writer.wait_closed()
  except (OSError,ConnectionError):pass
  await ws.close()

async def host_bridge(ws,port,on_control=None,metrics=None):
 if type(port) is not int or not 1<=port<=65535:raise ValueError('Invalid local emulator port')
 reader,writer=await asyncio.wait_for(asyncio.open_connection('127.0.0.1',port),10)
 await forward(ws,reader,writer,on_control,metrics)

async def guest_listener():
 accepted=asyncio.get_running_loop().create_future()
 def on_connect(reader,writer):
  if accepted.done():writer.close()
  else:accepted.set_result((reader,writer))
 server=await asyncio.start_server(on_connect,'127.0.0.1',0,limit=MAX_MESSAGE)
 return server,accepted,server.sockets[0].getsockname()[1]
