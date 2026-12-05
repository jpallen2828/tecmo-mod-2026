"""Rebuild MesenCE Windows native DLL from an extracted corresponding source tree."""
import argparse,concurrent.futures,os,subprocess,sys,xml.etree.ElementTree as ET
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--mingw-bin',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--jobs',type=int,default=8);p.add_argument('--legacy-controller-core',action='store_true');a=p.parse_args();src=a.source.resolve();tool=a.mingw_bin.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=True);env=os.environ.copy();env['PATH']=str(tool)+os.pathsep+env.get('PATH','');env['SOURCE_DATE_EPOCH']='1796385715';includes=[src,src/'Core',src/'Utilities',src/'Lua',src/'SevenZip',tool.parent/'include/directxmath'];items=[]
for part in ('Core','InteropDLL','Windows','Utilities','Lua','SevenZip'):
 for n in ET.parse(src/part/(part+'.vcxproj')).findall('.//{*}ClCompile[@Include]'):
  f=src/part/n.get('Include').replace('\\','/');items.append((f,out/(str(f.relative_to(src)).replace('\\','_').replace('/','_')+'.o')))
def compile_one(pair):
 f,dest=pair;c=f.suffix.lower()=='.c';cmd=[str(tool/('gcc.exe' if c else 'g++.exe')),'-std=c11' if c else '-std=c++17','-w','-O1','-DWIN32','-D_WIN32','-DNDEBUG','-D_WINDOWS','-D_USRDLL','-DINTEROPDLL_EXPORTS','-DTECMO_DISABLE_UPNP']+['-I'+str(i) for i in includes]+['-c',str(f),'-o',str(dest)];r=subprocess.run(cmd,env=env,capture_output=True,text=True);return f,dest,r.returncode,r.stderr
objects=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as pool:
 for f,obj,code,err in pool.map(compile_one,items):
  if code:print('Failed:',f,err,file=sys.stderr);sys.exit(code)
  objects.append(obj)
libs=['ws2_32','dinput8','xinput9_1_0','d3d11','d3dcompiler','dxguid','winmm','comctl32','gdi32','user32','ole32','oleaut32','uuid','shlwapi','version','dsound','setupapi','comdlg32','crypt32','wininet'];args=['-shared','-Wl,--no-insert-timestamp',('-Wl,--image-base,0x1c5dd0000' if a.legacy_controller_core else '-Wl,--image-base,0x246580000'),'-static-libgcc','-static-libstdc++','-o',str(out/'MesenCore.dll')]+[str(x) for x in sorted(objects)]+['-l'+x for x in libs];rsp=out/'link.rsp';rsp.write_text('\n'.join('"'+str(x).replace('\\','/')+'"' for x in args)+'\n');subprocess.run([str(tool/'g++.exe'),'@'+str(rsp)],env=env,check=True);print('Built',out/'MesenCore.dll')
