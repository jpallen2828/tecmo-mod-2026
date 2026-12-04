"""Exercise the production online coordinator with two real headless emulators."""
from pathlib import Path
import asyncio,json,shutil,sys,tempfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from websockets.asyncio.server import serve
from services.phase13.server import RoomServer
from app.phase11.core import prepare,translate_settings,DEFAULTS,digest
from app.phase13.coordinator import OnlineCoordinator
async def main():
 root=Path(tempfile.mkdtemp(prefix='tecmo-coordinator-'));bundle=ROOT/'builds/phase12/private-dropdown-v2/inputs/private-payload.zip';manifest=json.loads((bundle.parent/'version-manifest.json').read_text());custom=ROOT/'builds/phase13/mesen-native/Mesen.exe';engine=RoomServer()
 server=await serve(engine.handler,'127.0.0.1',0,compression=None,max_size=65536,max_queue=8);url='ws://127.0.0.1:'+str(server.sockets[0].getsockname()[1]);events={'host':[],'guest':[]};loop=asyncio.get_running_loop();agents=[]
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
  answer=await command(guest,'DESYNC')
  if answer!='DESYNC_OK':raise RuntimeError('Could not inject controlled test desynchronization')
  end=loop.time()+20;detected=False
  while loop.time()<end:
   if any(kind=='error' and 'synchronization mismatch' in data['message'] for kind,data in events['host']):detected=True;break
   if guest.session.process and guest.session.process.poll() is None:
    try: await command(guest,'DESYNC')
    except Exception: pass
   await asyncio.sleep(.1)
  if not detected:raise RuntimeError('Controlled desynchronization was not detected')
  end=loop.time()+10
  while loop.time()<end and host.session.process.poll() is None:await asyncio.sleep(.1)
  if host.session.process.poll() is None:raise RuntimeError('Desynchronized host did not stop')
  print('controlled desynchronization detected and stopped',flush=True)
  result={'status':'passed','controlled_desync_detected':True,'host_terminated':True}
  (ROOT/'builds/phase13/desync-probe-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
 finally:
  for agent in agents:agent.cancel()
  await asyncio.sleep(2);server.close();await server.wait_closed()
if __name__=='__main__':asyncio.run(main())
