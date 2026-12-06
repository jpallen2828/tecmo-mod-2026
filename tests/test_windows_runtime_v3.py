from pathlib import Path
import os,pytest
from app.phase13.windows_runtime_v3 import verified_windows_runtime,WINDOWS_EXECUTABLE_SHA,WINDOWS_NATIVE_SHA

ROOT=Path(os.environ.get('TECMO_WINDOWS_BASELINE',str(Path(__file__).resolve().parents[1])))
EXE=ROOT/'builds/startup-artifact/mesen-native/Mesen.exe'
DEPS=ROOT/'builds/startup-artifact/native-objects/Dependencies.zip'
@pytest.mark.skipif(not EXE.exists() or not DEPS.exists(),reason='Local Windows emulator build not present')
def test_reviewed_windows_runtime_inventory_and_modified_archive(tmp_path):
 binaries,inventory,identifier=verified_windows_runtime(EXE,DEPS)
 assert inventory=={'Mesen.exe':WINDOWS_EXECUTABLE_SHA,**WINDOWS_NATIVE_SHA}
 assert set(binaries)==set(WINDOWS_NATIVE_SHA) and len(identifier)==64
 damaged=tmp_path/'deps.zip';damaged.write_bytes(DEPS.read_bytes()+b'changed')
 with pytest.raises(ValueError,match='dependency archive differs'):verified_windows_runtime(EXE,damaged)

def test_real_runtime_identities_do_not_imply_cross_platform_approval():
 from app.phase13.compatibility_v3 import APPROVED_RUNTIMES,compatible_v3,PROTOCOL_V3
 from app.phase13.identity import online_identity
 from app.phase13.macos_v2 import EXECUTABLE_SHA256,RUNTIME_SHA256
 from app.phase13.windows_runtime_v3 import WINDOWS_EXECUTABLE_SHA,WINDOWS_NATIVE_SHA
 from app.phase13.compatibility_v3 import runtime_identity
 win_runtime=runtime_identity({'Mesen.exe':WINDOWS_EXECUTABLE_SHA,**WINDOWS_NATIVE_SHA})
 win=online_identity('a'*64,b'fixture',WINDOWS_EXECUTABLE_SHA);win.update(protocol_version=PROTOCOL_V3,platform='windows-x64',runtime_sha256=win_runtime)
 mac=online_identity('a'*64,b'fixture',EXECUTABLE_SHA256);mac.update(protocol_version=PROTOCOL_V3,platform='macos-x64',runtime_sha256=RUNTIME_SHA256)
 assert not compatible_v3(win,mac,APPROVED_RUNTIMES)
