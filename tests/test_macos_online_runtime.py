import hashlib

import pytest

from app.phase13 import macos_v2
from app.phase13.compatibility_v3 import runtime_identity


def test_macos_online_runtime_requires_pinned_complete_inventory(tmp_path, monkeypatch):
    exe = b'executable'
    core = b'native core'
    (tmp_path / 'Mesen').write_bytes(exe)
    (tmp_path / 'MesenCore.dylib').write_bytes(core)
    sha = lambda data: hashlib.sha256(data).hexdigest()
    inventory = {'Mesen': sha(exe), 'MesenCore.dylib': sha(core)}
    monkeypatch.setattr(macos_v2, 'EXECUTABLE_SHA256', sha(exe))
    monkeypatch.setattr(macos_v2, 'RUNTIME_SHA256', runtime_identity(inventory))
    assert macos_v2.verify_macos_runtime(tmp_path, 'Mesen', inventory, sha(exe)) == macos_v2.COMPATIBILITY
    with pytest.raises(ValueError, match='runtime'):
        macos_v2.verify_macos_runtime(tmp_path, 'Mesen', {'Mesen': sha(exe)}, sha(exe))
    (tmp_path / 'MesenCore.dylib').write_bytes(b'changed')
    with pytest.raises(ValueError, match='MesenCore'):
        macos_v2.verify_macos_runtime(tmp_path, 'Mesen', inventory, sha(exe))
