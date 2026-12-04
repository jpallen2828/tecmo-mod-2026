from pathlib import Path
import zipfile,os,subprocess
root=Path(__file__).resolve().parents[1];src=root/'builds/phase13/mesence-worktree/UI';nuget=Path(os.environ.get('NUGET_PACKAGES',str(Path.home()/'.nuget/packages')))
assets={'libHarfBuzzSharp.dll':nuget/'harfbuzzsharp.nativeassets.win32/8.3.1.1/runtimes/win-x64/native/libHarfBuzzSharp.dll','libSkiaSharp.dll':nuget/'skiasharp.nativeassets.win32/2.88.9/runtimes/win-x64/native/libSkiaSharp.dll'}
with zipfile.ZipFile(src/'Dependencies.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
 for p in (src/'Dependencies').rglob('*'):
  if p.is_file():z.write(p,p.relative_to(src/'Dependencies').as_posix())
 for name,path in assets.items():z.write(path,name)
 z.write(root/'builds/phase13/mesen-native/MesenCore.dll','MesenCore.dll');z.write(root/'builds/phase13/toolchain/ucrt64/bin/libwinpthread-1.dll','libwinpthread-1.dll')
env=os.environ.copy();env.update(DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_NOLOGO='1')
subprocess.run([str(root/'builds/phase13/dotnet-sdk/dotnet.exe'),'publish',str(src/'UI.csproj'),'-c','Release','-r','win-x64','--no-restore','--self-contained','true','-p:PublishSingleFile=true','-p:OptimizeUi=true','-p:SolutionDir=..\\','-o',str(root/'builds/phase13/mesen-native')],env=env,check=True)
