from pathlib import Path
import xml.etree.ElementTree as ET,subprocess,os,concurrent.futures
r=Path('builds/phase13/mesence-worktree').resolve();compiler=Path('builds/phase13/toolchain/ucrt64/bin/g++.exe').resolve();env=os.environ.copy();env['PATH']=str(compiler.parent)+os.pathsep+env['PATH']
files=[]
for name in ('Core','InteropDLL','Windows','Utilities'):
 for node in ET.parse(r/name/(name+'.vcxproj')).findall('.//{*}ClCompile[@Include]'):
  f=r/name/node.get('Include').replace('\\','/')
  if f.suffix.lower()=='.cpp':files.append(f)
selected=[p for p in files if p.name in ('GameServer.cpp','GameServerConnection.cpp','GameClientConnection.cpp','GameConnection.cpp','EmuApiWrapper.cpp','NetplayApiWrapper.cpp','WindowsKeyManager.cpp','Renderer.cpp','ArchiveReader.cpp')]
def run(f):
 cmd=[str(compiler),'-std=c++17','-w','-fsyntax-only','-D_WIN32','-DWIN32','-I'+str(r),'-I'+str(r/'Core'),'-I'+str(r/'Utilities'),'-I'+str(compiler.parent.parent/'include/directxmath'),str(f)]
 q=subprocess.run(cmd,capture_output=True,text=True,env=env)
 return str(f.relative_to(r)),q.returncode,q.stderr[:2500]
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
 for name,code,err in pool.map(run,selected):print(name,code,err,flush=True)
