"""Real two-emulator local relay diagnostic; no graphical windows are opened."""
from pathlib import Path
import argparse,asyncio,json,secrets,shutil,sys,tempfile,time,subprocess
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from websockets.asyncio.server import serve
from websockets.asyncio.client import connect
from services.phase13.server import RoomServer
from app.phase13.protocol import PROTOCOL,canonical,token
from app.phase13.bridge import host_bridge,guest_listener,forward
from app.phase11.core import prepare,translate_settings,DEFAULTS,digest
from app.phase12.session import prepare_session
from app.phase12.playbooks import TEAMS

async def main():
 parser=argparse.ArgumentParser();parser.add_argument('--p1',default='DEN');parser.add_argument('--p2',default='JAX');parser.add_argument('--book1',type=int,default=3);parser.add_argument('--book2',type=int,default=5);parser.add_argument('--delay-ms',type=float,default=0);parser.add_argument('--jitter-ms',type=float,default=0);parser.add_argument('--cycles',type=int,default=8);parser.add_argument('--passing',action='store_true');parser.add_argument('--speed',type=int,default=300);parser.add_argument('--tag',default='default');args=parser.parse_args()
 if args.p1 not in TEAMS or args.p2 not in TEAMS or args.p1==args.p2 or not 0<=args.book1<12 or not 0<=args.book2<12 or not 0<=args.delay_ms<=75 or not 0<=args.jitter_ms<=30 or not 0<=args.cycles<=110 or args.speed not in (100,300,600) or not args.tag.isalnum():raise ValueError('Invalid probe settings')
 base=Path(tempfile.mkdtemp(prefix='tecmo-relay-pair-'));manifest=json.loads((ROOT/'builds/phase12/private-dropdown-v2/inputs/version-manifest.json').read_text());bundle=ROOT/'builds/phase12/private-dropdown-v2/inputs/private-payload.zip'
 custom=ROOT/'builds/phase13/mesen-native/Mesen.exe';emu_sha=digest(custom.read_bytes());password=secrets.token_hex(32);engine=RoomServer(transport_delay=args.delay_ms/1000,transport_jitter=args.jitter_ms/1000);procs=[];servers=[];tasks=[];writers=[]
 async def message(ws,kind):
  for _ in range(50):
   obj=json.loads(await asyncio.wait_for(ws.recv(),30))
   if obj.get('type')=='error':raise RuntimeError('Room error: '+obj['message'])
   if obj.get('type')==kind:return obj
  raise RuntimeError('Missing room event')
 async def send(ws,**value):await ws.send(canonical(value))
 async def ipc_server():
  fut=asyncio.get_running_loop().create_future();secret=token()
  async def handler(reader,writer):
   try:
    line=(await asyncio.wait_for(reader.readline(),10)).decode().strip()
    if line!='AUTH '+secret or fut.done():writer.close();return
    writer.write(b'OK\n');await writer.drain();fut.set_result((reader,writer))
   except Exception as e:
    if not fut.done():fut.set_exception(e)
  server=await asyncio.start_server(handler,'127.0.0.1',0);servers.append(server)
  return server.sockets[0].getsockname()[1],secret,fut
 async def request(peer,command):
  reader,writer=peer;writer.write((command+'\n').encode());await writer.drain();return (await asyncio.wait_for(reader.readline(),15)).decode().strip()
 try:
  service=await serve(engine.handler,'127.0.0.1',0,compression=None,max_size=65536,max_queue=8);servers.append(service);url='ws://127.0.0.1:'+str(service.sockets[0].getsockname()[1])
  host=await connect(url,compression=None,max_size=65536,max_queue=8);guest=await connect(url,compression=None,max_size=65536,max_queue=8)
  await send(host,type='create',protocol=PROTOCOL);created=await message(host,'created');await send(guest,type='join',protocol=PROTOCOL,invite=created['invite']);await message(guest,'joined')
  temp=await asyncio.start_server(lambda r,w:w.close(),'127.0.0.1',0);native_port=temp.sockets[0].getsockname()[1];temp.close();await temp.wait_closed()
  guest_server,guest_accepted,guest_port=await guest_listener();servers.append(guest_server)
  sessions=[]
  for role in ('host','guest'):
   home=base/role;exe,rom,runtime=prepare(home,bundle,manifest);shutil.copyfile(custom,exe);translate_settings(runtime,DEFAULTS)
   match,script,config,_=prepare_session(home,rom,runtime,args.p1,args.book1,args.p2,args.book2,'online',manifest['graphics_manifest_sha256'],emu_sha,args.speed)
   ipc_port,secret,fut=await ipc_server();path=home/'control.tnp';path.write_text('\n'.join((role,str(ipc_port),secret,str(native_port if role=='host' else guest_port),password,str(TEAMS[args.p1]),str(TEAMS[args.p2])))+'\n',encoding='utf8')
   launch_args=[str(exe),'--testRunner','--timeout=600','--emulation.emulationspeed='+str(args.speed),'--nes.port2.type=NesController','--tecmo-session='+str(path)]
   if role=='host':launch_args.append(str(script))
   launch_args.append(str(match));sessions.append((role,launch_args,runtime,fut,config))
  if sessions[0][4]!=sessions[1][4]:raise RuntimeError('Independent preparations differ')
  identity=sessions[0][4]['online_identity']
  for ws in (host,guest):await send(ws,type='identity',identity=identity)
  await send(host,type='selection',team=args.p1,playbook=args.book1);await send(guest,type='selection',team=args.p2,playbook=args.book2)
  while True:
   state=await message(host,'state')
   if len(state['selections'])==2 and state['verified']:break
  for ws in (host,guest):await send(ws,type='ready',ready=True)
  while True:
   state=await message(host,'state')
   if state['ready'].get('host') and state['ready'].get('guest'):break
  for ws in (host,guest):await send(ws,type='prepared',configuration=sessions[0][4])
  while not (await message(host,'state'))['relay']:pass
  while not (await message(guest,'state'))['relay']:pass
  h=sessions[0];procs.append(await asyncio.create_subprocess_exec(*h[1],cwd=h[2],creationflags=subprocess.CREATE_NO_WINDOW,stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL))
  host_ipc=await asyncio.wait_for(h[3],45);writers.append(host_ipc[1]);status=(await asyncio.wait_for(host_ipc[0].readline(),50)).decode().strip();print('host',status,flush=True)
  if status!='HOST_READY':raise RuntimeError('Host native startup failed')
  go=asyncio.Event();metrics_host={};metrics_guest={}
  async def host_control(text):
   if json.loads(text)!={'type':'guest_synced'}:raise ValueError('Invalid relay control')
   go.set()
  tasks.append(asyncio.create_task(host_bridge(host,native_port,host_control,metrics_host)))
  g=sessions[1];procs.append(await asyncio.create_subprocess_exec(*g[1],cwd=g[2],creationflags=subprocess.CREATE_NO_WINDOW,stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL))
  guest_ipc=await asyncio.wait_for(g[3],45);writers.append(guest_ipc[1]);r,w=await asyncio.wait_for(guest_accepted,30);tasks.append(asyncio.create_task(forward(guest,r,w,metrics=metrics_guest)))
  status=(await asyncio.wait_for(guest_ipc[0].readline(),40)).decode().strip();print('guest',status,flush=True)
  if status=='GUEST_TCP_CONNECTED':status=(await asyncio.wait_for(guest_ipc[0].readline(),40)).decode().strip();print('guest',status,flush=True)
  if status!='GUEST_READY':raise RuntimeError('Guest did not synchronize')
  hs=await request(host_ipc,'SNAP');gs=await request(guest_ipc,'SNAP');print('initial',hs,gs,flush=True)
  if hs!=gs:raise RuntimeError('Initial states differ')
  await send(guest,type='guest_synced');await asyncio.wait_for(go.wait(),10)
  host_ipc[1].write(b'GO\n');await host_ipc[1].drain();status=(await asyncio.wait_for(host_ipc[0].readline(),10)).decode().strip()
  if status!='PLAYING':raise RuntimeError('Host did not start')
  if await request(host_ipc,'INPUT 8')!='INPUT_OK' or await request(guest_ipc,'INPUT 128')!='INPUT_OK':raise RuntimeError('Input injection failed')
  await asyncio.sleep(.5);applied=await request(host_ipc,'APPLIED');print('inputs',applied,flush=True)
  if applied!='APPLIED 8 128':raise RuntimeError('Both network inputs were not observed')
  await request(host_ipc,'INPUT 0');await request(guest_ipc,'INPUT 0');await asyncio.sleep(3)
  hf=int((await request(host_ipc,'CURRENT')).split()[1]);gf=int((await request(guest_ipc,'CURRENT')).split()[1]);frame=min(hf,gf)-10
  hh=await request(host_ipc,'FRAME '+str(frame));gh=await request(guest_ipc,'FRAME '+str(frame));print('matched',hh,gh,flush=True)
  if hh!=gh or hh=='FRAME_MISSING':raise RuntimeError('Matched frame states diverged')
  async def wait_frame(target):
   deadline=asyncio.get_running_loop().time()+35
   while int((await request(host_ipc,'CURRENT')).split()[1])<target:
    if asyncio.get_running_loop().time()>deadline:raise RuntimeError('Timed out waiting for gameplay')
    await asyncio.sleep(.1)
  async def press(peer,value,frames=8):
   start=int((await request(host_ipc,'CURRENT')).split()[1])
   if await request(peer,'INPUT '+str(value))!='INPUT_OK':raise RuntimeError('Input rejected')
   await wait_frame(start+frames)
   if await request(peer,'INPUT 0')!='INPUT_OK':raise RuntimeError('Input release rejected')
  await wait_frame(1900);await press(guest_ipc,128);await wait_frame(1950);await press(guest_ipc,128)
  await wait_frame(2900);await request(host_ipc,'SCREEN')
  await press(guest_ipc,129);await wait_frame(2965);await press(host_ipc,129);await wait_frame(3180)
  await request(host_ipc,'SCREEN');await press(host_ipc,128);await press(host_ipc,8,45);await wait_frame(3300)
  await request(host_ipc,'SCREEN');await request(guest_ipc,'SCREEN')
  async def both(value,frames):
   start=int((await request(host_ipc,'CURRENT')).split()[1])
   await request(host_ipc,'INPUT '+str(value));await request(guest_ipc,'INPUT '+str(value));await wait_frame(start+frames)
   await request(host_ipc,'INPUT 0');await request(guest_ipc,'INPUT 0')
  await wait_frame(3900)
  gameplay_start_bytes=dict(metrics_host);gameplay_started=time.monotonic()
  for turn in range(args.cycles):
   await request(host_ipc,'SCREEN')
   await both(130 if args.passing else 129,8);start=int((await request(host_ipc,'CURRENT')).split()[1]);await wait_frame(start+120)
   await both(130 if args.passing else 129,8);start=int((await request(host_ipc,'CURRENT')).split()[1]);await wait_frame(start+180)
   await both(128,8);
   if args.passing:await both(64,8)
   await both(8,300);start=int((await request(host_ipc,'CURRENT')).split()[1]);await wait_frame(start+300)
   print('natural play cycle',turn+1,flush=True)
  await request(host_ipc,'SCREEN');await request(guest_ipc,'SCREEN')
  hf=int((await request(host_ipc,'CURRENT')).split()[1]);gf=int((await request(guest_ipc,'CURRENT')).split()[1]);play_frame=min(hf,gf)-180
  play_h=await request(host_ipc,'FRAME '+str(play_frame));play_g=await request(guest_ipc,'FRAME '+str(play_frame))
  print('gameplay frame',play_h,play_g,flush=True)
  if play_h!=play_g or play_h=='FRAME_MISSING':raise RuntimeError('Gameplay diverged at a matched frame')
  record={'gameplay_host_upload_bytes':metrics_host.get('upload_bytes',0)-gameplay_start_bytes.get('upload_bytes',0),'gameplay_host_download_bytes':metrics_host.get('download_bytes',0)-gameplay_start_bytes.get('download_bytes',0),'gameplay_elapsed_seconds':round(time.monotonic()-gameplay_started,3),'pass_controls_exercised':args.passing,'gameplay_frame_hash':play_h,'scripted_play_cycles':args.cycles,'emulation_speed_percent':args.speed,'teams':[args.p1,args.p2],'playbooks':[args.book1,args.book2],'injected_one_way_delay_ms':args.delay_ms,'injected_jitter_ms':args.jitter_ms,'status':'passed','rom_sha256':sessions[0][4]['prepared_rom_sha256'],'initial_snapshot':hs,'frame_hash':hh,'applied':applied,'host_transport_bytes':metrics_host,'guest_transport_bytes':metrics_guest}
  print(json.dumps(record,indent=2),flush=True);(ROOT/('builds/phase13/relay-probe-'+args.tag+'.json')).write_text(json.dumps(record,indent=2)+'\n')
 finally:
  for w in writers:
   try:w.write(b'QUIT\n');await w.drain();w.close()
   except Exception:pass
  for p in procs:
   try:await asyncio.wait_for(p.wait(),10)
   except asyncio.TimeoutError:p.terminate();await p.wait()
  for t in tasks:
   if not t.done():t.cancel()
  await asyncio.gather(*tasks,return_exceptions=True)
  for s in servers:s.close()
  for s in servers:await s.wait_closed()
if __name__=='__main__':asyncio.run(main())
