"""Exercise the production online coordinator with two real headless emulators."""
from pathlib import Path
import argparse,asyncio,json,shutil,sys,tempfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from websockets.asyncio.server import serve
from services.phase13.server import RoomServer
from app.phase11.core import prepare,translate_settings,DEFAULTS,digest
from app.phase13.coordinator import OnlineCoordinator
async def main():
 root=Path(tempfile.mkdtemp(prefix='tecmo-coordinator-'));bundle=ROOT/'builds/phase12/private-dropdown-v2/inputs/private-payload.zip';manifest=json.loads((bundle.parent/'version-manifest.json').read_text());custom=ROOT/'builds/phase13/mesen-native/Mesen.exe';engine=RoomServer()
 parser=argparse.ArgumentParser();parser.add_argument('--service-url');parser.add_argument('--service-shutdown',action='store_true');args=parser.parse_args()
 server=None
 if args.service_url:
  from app.phase13.bridge import validate_production_endpoint
  url=validate_production_endpoint(args.service_url)
  if args.service_shutdown:raise ValueError('Cannot shut down a remote service')
 else:
  server=await serve(engine.handler,'127.0.0.1',0,compression=None,max_size=65536,max_queue=8);url='ws://127.0.0.1:'+str(server.sockets[0].getsockname()[1])
 events={'host':[],'guest':[]};loop=asyncio.get_running_loop();agents=[]
 def callback(role):
  def f(kind,data):loop.call_soon_threadsafe(events[role].append,(kind,data))
  return f
 async def wait(role,predicate,timeout=90):
  end=loop.time()+timeout
  while loop.time()<end:
   for event in events[role]:
    if event[0]=='error':raise RuntimeError(role+' '+event[1]['message'])
    if predicate(*event):return event
   await asyncio.sleep(.1)
  raise TimeoutError(role+' event timeout')
 async def command(agent,cmd):return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(agent.test_command(cmd),agent.loop))
 try:
  for role in ('host','guest'):
   home=root/role;exe,rom,runtime=prepare(home,bundle,manifest);shutil.copyfile(custom,exe);translate_settings(runtime,DEFAULTS)
   checked=dict(manifest);checked['emulator_sha256']=digest(exe.read_bytes())
   agents.append(OnlineCoordinator(home,(exe,rom,runtime),checked,DEFAULTS,callback(role),headless=True))
  host,guest=agents;host.start(url,'host',None,'DEN',3)
  invite=(await wait('host',lambda k,d:k=='room'))[1]['invite'];guest.start(url,'guest',invite,'JAX',5)
  for role in ('host','guest'):await wait(role,lambda k,d:k=='state' and d['state']['verified'] and len(d['state']['selections'])==2)
  host.submit('ready',True);guest.submit('ready',True)
  for role in ('host','guest'):await wait(role,lambda k,d:k=='playing')
  print('both coordinators report playing',flush=True)
  await command(host,'INPUT 8');await command(guest,'INPUT 128');await asyncio.sleep(.4)
  applied=await command(host,'APPLIED');print('applied',applied,flush=True)
  if applied!='APPLIED 8 128':raise RuntimeError('Inputs not observed')
  await command(host,'INPUT 0');await command(guest,'INPUT 0');await wait('host',lambda k,d:k=='verified',timeout=15)
  latency=(await wait('host',lambda k,d:k=='latency',timeout=15))[1]['milliseconds']
  print('ongoing state check and opponent RTT verified',latency,flush=True)
  frame=min(int((await command(host,'CURRENT')).split()[1]),int((await command(guest,'CURRENT')).split()[1]))-10
  a=await command(host,'FRAME '+str(frame));b=await command(guest,'FRAME '+str(frame));print('matched',a,b,flush=True)
  if a!=b or a=='FRAME_MISSING':raise RuntimeError('State mismatch')
  shutdown=args.service_shutdown
  if shutdown:server.close()
  else:guest.cancel()
  deadline=loop.time()+15
  while loop.time()<deadline and (host.session.process is None or host.session.process.poll() is None):await asyncio.sleep(.1)
  if host.session.process is None or host.session.process.poll() is None:raise RuntimeError('Host continued after guest disconnect')
  if shutdown:
   while loop.time()<deadline and guest.session.process.poll() is None:await asyncio.sleep(.1)
   if guest.session.process.poll() is None:raise RuntimeError('Guest continued after service shutdown')
  print(('service shutdown' if shutdown else 'guest disconnect')+' terminated host',flush=True)
  result={'status':'passed','actual_two_emulator_instances':True,'both_playing':True,'ongoing_state_check':True,'opponent_rtt_ms':latency,'cause':'service shutdown' if shutdown else 'guest disconnect','host_terminated':True,'guest_terminated':guest.session.process.poll() is not None,'applied':applied,'frame_hash':a}
  (ROOT/('builds/phase13/coordinator-service-shutdown.json' if shutdown else 'builds/phase13/coordinator-probe-result.json')).write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
 finally:
  for agent in agents:agent.cancel()
  await asyncio.sleep(2)
  if server is not None:server.close();await server.wait_closed()
if __name__=='__main__':asyncio.run(main())
