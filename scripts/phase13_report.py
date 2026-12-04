"""Write the final non-proprietary Phase 13 review archive exactly once."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
root=Path(__file__).resolve().parents[1]
target=root/'builds/phase13/Tecmo-Mod-Phase-13-Reports.zip'
names=['README.md','services/__init__.py','tools/mesence-source/LICENSE','docs/PHASE13_FINDINGS.md','docs/PHASE13_IMPLEMENTATION_CHECKLIST.md','docs/UNRESOLVED_QUESTIONS.md','docs/ROM_AUDIT.md','services/phase13/README.md','services/phase13/tecmo-room.service','packaging/requirements-phase13.txt','packaging/requirements-phase13-lock.txt','patches/mesence/phase13-complete.patch','scripts/phase11_package.py','scripts/phase11_entry.py','builds/phase13/private-candidate-v4/selftest-result.json','builds/phase13/native-probe-result.json','builds/phase13/coordinator-probe-result.json','builds/phase13/coordinator-service-shutdown.json','builds/phase13/desync-probe-result.json']
for pattern in ('app/phase11/*.py','app/phase12/*.py','app/phase13/*.py','services/phase13/*.py','tests/test_phase11*.py','tests/test_phase12*.py','tests/test_phase13*.py','scripts/phase13*.py','builds/phase13/relay-probe-*.json'):
 names += [str(p.relative_to(root)).replace('\\','/') for p in root.glob(pattern)]
with ZipFile(target,'x',compression=ZIP_DEFLATED,compresslevel=9) as z:
 for name in sorted(set(names)):
  p=root/name
  if p.is_file():z.write(p,name)
print(target)
with ZipFile(target) as z:
 assert z.testzip() is None
 assert not any(x.lower().endswith(('.nes','.exe','.dll','.png','.zip','.tnp')) for x in z.namelist())
 print('Verified',len(z.namelist()),'review files; no ROM, executable, art, archive or session credentials')
