from pathlib import Path
import subprocess,os
root=Path.cwd();bin=(root/'builds/phase13/toolchain/ucrt64/bin').resolve();out=root/'builds/phase13/mesen-native';out.mkdir(exist_ok=True);objects=sorted((root/'builds/phase13/native-objects-v2').glob('*.o'))
args=['-shared','-Wl,--no-insert-timestamp','-static-libgcc','-static-libstdc++','-o',str((out/'MesenCore.dll').resolve())]+[str(p.resolve()) for p in objects]+['-lws2_32','-ldinput8','-lxinput9_1_0','-ld3d11','-ld3dcompiler','-ldxguid','-lwinmm','-lcomctl32','-lgdi32','-luser32','-lole32','-loleaut32','-luuid','-lshlwapi','-lversion','-ldsound','-lsetupapi','-lcomdlg32','-lcrypt32','-lwininet']
response=out/'link.rsp';response.write_text('\n'.join('"'+x.replace('\\','/')+'"' for x in args)+'\n',encoding='utf8');env=os.environ.copy();env['PATH']=str(bin)+os.pathsep+env['PATH']
r=subprocess.run([str(bin/'g++.exe'),'@'+str(response.resolve())],capture_output=True,text=True,env=env);print('exit',r.returncode);print(r.stderr[:6000]);raise SystemExit(r.returncode)
