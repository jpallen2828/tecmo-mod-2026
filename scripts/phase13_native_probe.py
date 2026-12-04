"""Real two-process MesenCE direct-loopback diagnostic, no UI or network exposure."""
from pathlib import Path
import json,os,secrets,shutil,socket,subprocess,sys,tempfile,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from app.phase11.core import prepare,translate_settings,DEFAULTS,digest
from app.phase12.session import prepare_session
from app.phase13.protocol import token
manifest=json.loads((ROOT/'builds/phase12/private-dropdown-v2/inputs/version-manifest.json').read_text());bundle=ROOT/'builds/phase12/private-dropdown-v2/inputs/private-payload.zip'
custom=ROOT/'builds/phase13/mesen-native/Mesen.exe';base=Path(tempfile.mkdtemp(prefix='tecmo-native-pair-'));emulator_sha=digest(custom.read_bytes());password=secrets.token_hex(32)
def listener():
 s=socket.socket();s.bind(('127.0.0.1',0));s.listen(1);s.settimeout(50);return s
probe=listener();port=probe.getsockname()[1];probe.close();procs=[];peers=[];result={}
try:
 sessions=[]
 for role in ('host','guest'):
  home=base/role;exe,rom,runtime=prepare(home,bundle,manifest);shutil.copyfile(custom,exe);translate_settings(runtime,DEFAULTS)
  session,script,config,edits=prepare_session(home,rom,runtime,'DEN',3,'JAX',5,'online',manifest['graphics_manifest_sha256'],emulator_sha)
  ipc=listener();secret=token();path=home/'control.tnp';path.write_text('\n'.join((role,str(ipc.getsockname()[1]),secret,str(port),password,'3','2'))+'\n',encoding='utf8')
  args=[str(exe),'--testRunner','--enableStdout','--timeout=75','--nes.port2.type=NesController','--tecmo-session='+str(path)]
  if role=='host':args.append(str(script))
  args.append(str(session));sessions.append((role,args,runtime,ipc,secret,config))
 result['matching_configuration']=sessions[0][5]==sessions[1][5];result['match_sha256']=sessions[0][5]['prepared_rom_sha256']
 if not result['matching_configuration']:raise RuntimeError('Online match configuration mismatch')
 def launch(sess):
  role,args,runtime,ipc,secret,_=sess
  log=(runtime/'native-probe.log').open('wb');proc=subprocess.Popen(args,cwd=runtime,creationflags=subprocess.CREATE_NO_WINDOW,stdout=log,stderr=log);procs.append(proc)
  conn,_=ipc.accept();ipc.close();conn.settimeout(45);f=conn.makefile('rwb',buffering=0);peers.append((conn,f))
  if f.readline().decode().strip()!='AUTH '+secret:raise RuntimeError('IPC authentication failed')
  f.write(b'OK\n');status=f.readline().decode().strip()
  if status.startswith('GUEST_TCP_'):
   print(role,'status',status,flush=True);status=f.readline().decode().strip()
  print(role,'status',status,flush=True)
  if status!=('HOST_READY' if role=='host' else 'GUEST_READY'):
   time.sleep(0.2);print('process return code',proc.poll(),flush=True);print('log', (runtime/'native-probe.log').read_text(errors='replace')[-3000:],flush=True)
   raise RuntimeError('Native synchronization failed: '+status)
  return f
 host=launch(sessions[0])
 table=subprocess.run(['netstat','-ano','-p','tcp'],capture_output=True,text=True,timeout=10).stdout
 listeners=[line.strip() for line in table.splitlines() if (':'+str(port)+' ') in line and 'LISTENING' in line]
 if not any('127.0.0.1:'+str(port) in line for line in listeners) or any('0.0.0.0:'+str(port) in line for line in listeners):raise RuntimeError('Native server is not loopback-only')
 bad=socket.create_connection(('127.0.0.1',port),timeout=5);bad.sendall(b'\xff\xff\xff\xff\x00');bad.close();time.sleep(.3)
 if procs[0].poll() is not None:raise RuntimeError('Malformed packet crashed host')
 result['loopback_only']=True;result['malformed_packet_rejected']=True
 guest=launch(sessions[1])
 def request(stream,cmd):
  stream.write((cmd+'\n').encode());return stream.readline().decode().strip()
 initial_host=request(host,'SNAP');initial_guest=request(guest,'SNAP');print('initial snapshots',initial_host,initial_guest,flush=True)
 if initial_host!=initial_guest:raise RuntimeError('Initial synchronized memory snapshots differ')
 host.write(b'GO\n');status=host.readline().decode().strip();print('host',status,flush=True)
 if status!='PLAYING':raise RuntimeError('Host did not start')
 if request(host,'INPUT 8')!='INPUT_OK' or request(guest,'INPUT 128')!='INPUT_OK':raise RuntimeError('Synthetic input rejected')
 time.sleep(0.4)
 applied=request(host,'APPLIED');print('host-applied inputs',applied,flush=True)
 if applied!='APPLIED 8 128':raise RuntimeError('Host did not apply both synthetic inputs')
 if request(host,'INPUT 0')!='INPUT_OK' or request(guest,'INPUT 0')!='INPUT_OK':raise RuntimeError('Synthetic input release rejected')
 time.sleep(3)
 host_frame=int(request(host,'CURRENT').split()[1]);guest_frame=int(request(guest,'CURRENT').split()[1]);frame=min(host_frame,guest_frame)-10
 host_hash=request(host,'FRAME '+str(frame));guest_hash=request(guest,'FRAME '+str(frame));print('frame-aligned hashes',host_hash,guest_hash,flush=True)
 if host_hash!=guest_hash or host_hash=='FRAME_MISSING':raise RuntimeError('Emulator states diverged at a matched frame')
 result['matched_frame_hash']=host_hash;result['observed_applied_inputs']=applied
 result['initial_snapshot']=initial_host;result['synthetic_inputs_accepted']=True
 result.update(host_ready=True,guest_synchronized=True,host_playing=True,alive=[p.poll() is None for p in procs])
 if not all(result['alive']):raise RuntimeError('Emulator exited during play')
 for c,f in peers:f.write(b'QUIT\n')
 for p in procs:p.wait(timeout=12)
 result['exit_codes']=[p.returncode for p in procs];print(json.dumps(result,indent=2),flush=True)
 (ROOT/'builds/phase13/native-probe-result.json').write_text(json.dumps(result,indent=2)+'\n')
finally:
 for c,f in peers:
  try:f.close();c.close()
  except OSError:pass
 for p in procs:
  if p.poll() is None:p.terminate();p.wait(timeout=10)
