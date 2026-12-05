"""Reconstruct the exact legacy or HD MesenCE embedded dependencies ZIP."""
import argparse,hashlib,json,zipfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--metadata',type=Path,required=True);p.add_argument('--core',type=Path,required=True);p.add_argument('--harfbuzz',type=Path,required=True);p.add_argument('--skia',type=Path,required=True);p.add_argument('--winpthread',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();items=json.loads(a.metadata.read_text());special={'MesenCore.dll':a.core,'libHarfBuzzSharp.dll':a.harfbuzz,'libSkiaSharp.dll':a.skia,'libwinpthread-1.dll':a.winpthread}
with zipfile.ZipFile(a.output,'w') as z:
 for e in items:
  name=e['name'];file=special.get(name,a.source/'UI/Dependencies'/name);data=file.read_bytes();actual=hashlib.sha256(data).hexdigest()
  if name!='MesenCore.dll' and actual!=e['sha256']:raise ValueError('Dependency identity mismatch: '+name)
  if name=='MesenCore.dll' and actual not in (e['sha256'],'bce66b5ec66bda1af005f4f974659a7e561cf59b1e796403b6773298b7b9500d'):raise ValueError('Unknown core binary')
  info=zipfile.ZipInfo(name,tuple(e['date']));info.compress_type=e['compression'];info.create_system=e['create_system'];info.external_attr=e['external_attr'];info.internal_attr=e['internal_attr'];z.writestr(info,data)
print('Wrote',a.output,'sha256',hashlib.sha256(a.output.read_bytes()).hexdigest())
