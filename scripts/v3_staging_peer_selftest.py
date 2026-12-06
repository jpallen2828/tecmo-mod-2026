"""Exercise two staging peer processes with real Windows MesenCE instances."""
import asyncio,json,os,sys,tempfile
from pathlib import Path
from websockets.asyncio.server import serve
from services.phase13.server import RoomServer,read_v3_allowlist
ROOT=Path(__file__).resolve().parents[1]; candidate=ROOT/'builds/phase14/v3-windows-staging-v3/inputs';win=['windows-x64','11157893f2a95a68605dc0622dbc6566168c6da7e4c37cd3534a3c7b1d7b33da','fbb388ef67462f646a1dde06a2549561a6085e0027f7f5ffc9ebcaa2715614c1'];mac=['macos-x64','a6c4872e4471e4dc09115f3f86d57362ef37e233384f100ffc566fc1e3e25a96','92f8c3bd1d9cdee349d04789db99d2deca28837f7b738a8633ec9f80c77735cb']
async def main():
 with tempfile.TemporaryDirectory(prefix='tecmo-v3-peers-') as tmp:
  t=Path(tmp);policy_path=t/'policy.json';policy_path.write_text(json.dumps({'runtimes':{win[0]:[win[1:]],mac[0]:[mac[1:]]},'combinations':[[win,mac]]}));policy=read_v3_allowlist(policy_path);server=await serve(RoomServer(v3_approved=policy).handler,'127.0.0.1',0,compression=None,max_size=65536);url='ws://127.0.0.1:'+str(server.sockets[0].getsockname()[1]);procs=[]
  async def launch(role,invite=None):
   args=[sys.executable,str(ROOT/'scripts/v3_staging_peer.py'),'--role',role,'--url',url,'--home',str(t/role),'--bundle',str(candidate/'private-payload.zip'),'--manifest',str(candidate/'version-manifest.json'),'--policy',str(policy_path)]
   if invite:args+=['--invite',invite]
   p=await asyncio.create_subprocess_exec(*args,stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE,creationflags=getattr(__import__('subprocess'),'CREATE_NO_WINDOW',0));procs.append(p);return p
  async def read(p):
   line=await asyncio.wait_for(p.stdout.readline(),150)
   if not line:raise RuntimeError((await p.stderr.read()).decode(errors='replace'))
   return json.loads(line)
  try:
   host=await launch('host');first=await read(host);assert first['event']=='room';guest=await launch('guest',first['invite']);h,g=await asyncio.gather(read(host),read(guest));assert h['event']==g['event']=='playing'
   async def command(p,value):
    p.stdin.write((value+'\n').encode());await p.stdin.drain();reply=await read(p);assert reply['request']==value;return reply['result']
   await asyncio.gather(command(host,'INPUT 8'),command(guest,'INPUT 128'));await asyncio.sleep(.8);applied=await command(host,'APPLIED');assert applied=='APPLIED 8 128';await asyncio.gather(command(host,'INPUT 0'),command(guest,'INPUT 0'))
   current=await asyncio.gather(command(host,'CURRENT'),command(guest,'CURRENT'));frame=min(int(x.split()[1]) for x in current)-10;hashes=await asyncio.gather(command(host,'FRAME '+str(frame)),command(guest,'FRAME '+str(frame)));print('applied',applied,'frame hashes match',hashes[0]==hashes[1] and hashes[0]!='FRAME_MISSING');assert hashes[0]==hashes[1] and hashes[0]!='FRAME_MISSING'
   for p in procs:p.stdin.write(b'QUIT\n');await p.stdin.drain()
   exits=await asyncio.gather(*(asyncio.wait_for(p.wait(),30) for p in procs));print('peer exits',exits);assert exits==[0,0]
  finally:
   for p in procs:
    if p.returncode is None:p.terminate();await p.wait()
   server.close();await server.wait_closed()
asyncio.run(main())
