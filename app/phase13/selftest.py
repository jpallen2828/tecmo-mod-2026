"""Packaged, headless, two-emulator relay self-test."""
from __future__ import annotations
import asyncio
from websockets.asyncio.server import serve
from services.phase13.server import RoomServer
from app.phase11.core import prepare,translate_settings,DEFAULTS
from .coordinator import OnlineCoordinator

async def selftest_online(home,bundle,manifest,base=None,v3_approved=None,lan=False):
 if manifest.get('online_protocol')=='tecmo-online-v3' and v3_approved is None:
  from .compatibility_v3 import APPROVED_RUNTIMES
  v3_approved=APPROVED_RUNTIMES
 loop=asyncio.get_running_loop();events={'host':[],'guest':[]};agents=[];server=None
 url=manifest.get('online_endpoint')
 if lan:
  url=''
 elif url:
  from .bridge import validate_production_endpoint
  validate_production_endpoint(url)
 else:
  server=await serve(RoomServer(v3_approved=v3_approved).handler,'127.0.0.1',0,compression=None,max_size=65536,max_queue=8)
  url='ws://127.0.0.1:'+str(server.sockets[0].getsockname()[1])
 def callback(role):
  def send(kind,data):loop.call_soon_threadsafe(events[role].append,(kind,data))
  return send
 async def wait(role,predicate,timeout=90):
  end=loop.time()+timeout
  while loop.time()<end:
   for kind,data in events[role]:
    if kind=='error':raise RuntimeError(role+': '+data['message'])
    if predicate(kind,data):return data
   await asyncio.sleep(.1)
  raise TimeoutError(role+' online self-test timed out')
 async def command(agent,value):
  return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(agent.test_command(value),agent.loop))
 try:
  for role in ('host','guest'):
   peer_home=home/('online-selftest-'+role)
   exe,rom,runtime=prepare(peer_home,bundle,manifest,base);translate_settings(runtime,DEFAULTS)
   agents.append(OnlineCoordinator(peer_home,(exe,rom,runtime),manifest,DEFAULTS,callback(role),headless=True,v3_approved=v3_approved))
  host,guest=agents;host.start(url,'host',None,'DEN',5,lan=lan)
  invite=(await wait('host',lambda k,d:k=='room'))['invite'];guest.start(url,'guest',invite,'JAX',5,lan=lan)
  for role in ('host','guest'):await wait(role,lambda k,d:k=='state' and d['state']['verified'] and len(d['state']['selections'])==2)
  host.submit('ready',True);guest.submit('ready',True)
  for role in ('host','guest'):await wait(role,lambda k,d:k=='playing')
  await command(host,'INPUT 8');await command(guest,'INPUT 128');await asyncio.sleep(.4)
  applied=await command(host,'APPLIED')
  if applied!='APPLIED 8 128':raise RuntimeError('Both netplay inputs were not observed')
  await command(host,'INPUT 0');await command(guest,'INPUT 0')
  await wait('host',lambda k,d:k=='verified',15)
  latency=(await wait('host',lambda k,d:k=='latency',15))['milliseconds']
  frame=min(int((await command(host,'CURRENT')).split()[1]),int((await command(guest,'CURRENT')).split()[1]))-10
  a=await command(host,'FRAME '+str(frame));b=await command(guest,'FRAME '+str(frame))
  if a!=b or a=='FRAME_MISSING':raise RuntimeError('Matched emulator state differs')
  return {'status':'passed','emulators':2,'relay':'private LAN TLS' if lan else ('production WSS' if server is None else 'local WebSocket'),'controller_inputs':applied,'matched_frame_hash':a,'ongoing_state_check':'passed','playbooks':[5,5],'opponent_rtt_ms':latency}
 finally:
  for agent in agents:agent.cancel()
  end=loop.time()+15
  while loop.time()<end and any(not any(k=='finished' for k,_ in events[role]) for role in ('host','guest')[:len(agents)]):await asyncio.sleep(.1)
  if server is not None:server.close();await server.wait_closed()
