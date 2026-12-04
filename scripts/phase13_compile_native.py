"""Experimental MinGW compile of the pinned Windows MesenCE native core."""
from pathlib import Path
import xml.etree.ElementTree as ET,subprocess,os,concurrent.futures,sys
root=Path(__file__).resolve().parents[1];src=(root/'builds/phase13/mesence-worktree').resolve();tool=(root/'builds/phase13/toolchain/ucrt64/bin').resolve();obj=(root/'builds/phase13/native-objects-v2').resolve();obj.mkdir(exist_ok=True)
env=os.environ.copy();env['PATH']=str(tool)+os.pathsep+env['PATH'];items=[]
for part in ('Core','InteropDLL','Windows','Utilities','Lua','SevenZip'):
 for n in ET.parse(src/part/(part+'.vcxproj')).findall('.//{*}ClCompile[@Include]'):
  f=src/part/n.get('Include').replace('\\','/');out=obj/(str(f.relative_to(src)).replace('\\','_').replace('/','_')+'.o')
  items.append((f,out))
if '--probe' in sys.argv:
 items=[pair for i,pair in enumerate(items) if i%19==0 or pair[0].name in ('EmuApiWrapper.cpp','Renderer.cpp','GameServerConnection.cpp')]
includes=[src,src/'Core',src/'Utilities',src/'Lua',src/'SevenZip',tool.parent/'include/directxmath']
def compile_one(item):
 f,out=item
 if out.exists() and out.stat().st_mtime_ns>=f.stat().st_mtime_ns:return f,0,''
 c=f.suffix.lower()=='.c';compiler=tool/('gcc.exe' if c else 'g++.exe')
 cmd=[str(compiler),'-std=c11' if c else '-std=c++17','-w','-O1','-DWIN32','-D_WIN32','-DNDEBUG','-D_WINDOWS','-D_USRDLL','-DINTEROPDLL_EXPORTS','-DTECMO_DISABLE_UPNP']+['-I'+str(i) for i in includes]+['-c',str(f),'-o',str(out)]
 p=subprocess.run(cmd,capture_output=True,text=True,env=env)
 return f,p.returncode,p.stderr
errors=[];completed=0
with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
 for f,code,err in pool.map(compile_one,items):
  completed+=1
  if code:errors.append((str(f.relative_to(src)),err[:3000]));print('FAILED',f.relative_to(src),err[:3000],flush=True)
  elif completed%25==0:print('compiled',completed,'of',len(items),flush=True)
print('compiled',completed,'failures',len(errors),flush=True)
if errors:sys.exit(1)
