"""Run one real v3 emulator peer against an isolated loopback staging relay.

A secure tunnel may expose the same staging relay as loopback on each machine.
This is a private diagnostic: policy combinations do not imply release approval.
"""
from __future__ import annotations
import argparse,asyncio,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from app.phase11.core import prepare,translate_settings,DEFAULTS
from app.phase13.coordinator import OnlineCoordinator
from services.phase13.server import read_v3_allowlist

def main():
 p=argparse.ArgumentParser();p.add_argument('--role',choices=('host','guest'),required=True);p.add_argument('--url',required=True);p.add_argument('--invite');p.add_argument('--home',type=Path,required=True);p.add_argument('--bundle',type=Path,required=True);p.add_argument('--manifest',type=Path,required=True);p.add_argument('--policy',type=Path,required=True);a=p.parse_args()
 if a.role=='guest' and not a.invite:p.error('guest requires --invite')
 if not (a.url.startswith('ws://127.0.0.1:') or a.url.startswith('ws://localhost:')):p.error('staging relay must be local loopback or securely tunneled')
 manifest=json.loads(a.manifest.read_text());manifest['online_protocol']='tecmo-online-v3';policy=read_v3_allowlist(a.policy);resources=prepare(a.home,a.bundle,manifest);translate_settings(resources[2],DEFAULTS)
 async def run():
  loop=asyncio.get_running_loop();events=asyncio.Queue();agent=None
  def notify(kind,data):loop.call_soon_threadsafe(events.put_nowait,(kind,data))
  async def command(value):return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(agent.test_command(value),agent.loop))
  try:
   agent=OnlineCoordinator(a.home,resources,manifest,DEFAULTS,notify,headless=True,v3_approved=policy);agent.start(a.url,a.role,a.invite,'DEN' if a.role=='host' else 'JAX',5);ready=False
   while True:
    kind,data=await asyncio.wait_for(events.get(),110)
    if kind=='room' and a.role=='host':print(json.dumps({'event':'room','invite':data['invite']}),flush=True)
    if kind=='error':raise RuntimeError(data.get('message','online error'))
    if kind=='state' and not ready and data['state']['verified'] and len(data['state']['selections'])==2:agent.submit('ready',True);ready=True
    if kind=='playing':break
    if kind=='finished':raise RuntimeError('Peer stopped before gameplay')
   print(json.dumps({'event':'playing','role':a.role}),flush=True)
   while True:
    line=await asyncio.to_thread(sys.stdin.readline)
    if not line or line.strip()=='QUIT':break
    value=line.strip()
    is_input=value.startswith('INPUT ') and value[6:].isdigit() and 0<=int(value[6:])<=255
    if value not in ('APPLIED','CURRENT','SCREEN') and not is_input and not (value.startswith('FRAME ') and value[6:].isdigit()):raise ValueError('Unsupported staging command')
    result=await command(value)
    print(json.dumps({'event':'command','request':value,'result':result}),flush=True)
  finally:
   if agent:agent.shutdown()
 asyncio.run(run())
if __name__=='__main__':main()
