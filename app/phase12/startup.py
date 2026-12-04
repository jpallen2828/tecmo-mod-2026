"""Experimental local-match startup sequence; must be validated before launch integration."""
from .playbooks import TEAMS

def local_startup(team1,team2,test=False,cpu=False):
 if team1 not in TEAMS or team2 not in TEAMS or team1==team2:raise ValueError('Two distinct valid teams are required')
 steps=[];frame=0
 def run(n,button=None,port=0):
  nonlocal frame
  if button:steps.append((frame,frame+n,button.lower(),port))
  frame+=n
 for n,k in ((60,None),(2,'start'),(90,None),(2,'select'),(15,None),(2,'start'),(90,None)):run(n,k)
 pos=[0,1]; goals=[TEAMS[team1],TEAMS[team2]]
 def move(port,target):
  while pos[port]!=target:
   pos[port]=(pos[port]+1)%12
   if pos[port]==pos[1-port]:pos[port]=(pos[port]+1)%12
   run(2,'down',port);run(8)
 if goals[0]==1:move(1,2)
 move(0,goals[0]);move(1,goals[1]);check=frame
 run(2,'a');run(8);run(2,'a',1);run(60);run(2,'start');end=frame
 lines=['local frame=0','function input()',f' if frame < {end} then','  local a={start=false,select=false,a=false,b=false,up=false,down=false,left=false,right=false}; local b={start=false,select=false,a=false,b=false,up=false,down=false,left=false,right=false}']
 for start,stop,key,port in steps:lines.append(f'  if frame >= {start} and frame < {stop} then '+('a' if port==0 else 'b')+f'.{key}=true end')
 lines+=['  emu.setInput(a,0,0); emu.setInput(b,0,1)',' end','end','function tick()',' frame=frame+1',f' if frame == {check} then',f'  if emu.read(0xaa,emu.memType.nesMemory) ~= {goals[0]} or emu.read(0xab,emu.memType.nesMemory) ~= {goals[1]} then emu.stop(11) end',' end']
 lines += [f' if frame > {end} and (emu.read(0xaa,emu.memType.nesMemory) ~= {goals[0]} or emu.read(0xab,emu.memType.nesMemory) ~= {goals[1]}) then emu.stop(14) end']
 if cpu:lines += [f' if frame == {end-2} then', '  if emu.read(2,emu.memType.nesMemory) ~= 0x30 then emu.stop(13) end', '  emu.write(2,0x20,emu.memType.nesMemory)', ' end']
 if test:lines += [f' if frame == {end+1500} then',f'  if emu.read(0xaa,emu.memType.nesMemory)=={goals[0]} and emu.read(0xab,emu.memType.nesMemory)=={goals[1]} and emu.read(0xb0,emu.memType.nesMemory)=={0 if cpu else 17} and emu.read(2,emu.memType.nesMemory)=={32 if cpu else 48} then emu.stop(0) else emu.stop(12) end',' end']
 lines+=['end','emu.addEventCallback(input,emu.eventType.inputPolled)','emu.addEventCallback(tick,emu.eventType.endFrame)']
 return '\n'.join(lines)+'\n'
